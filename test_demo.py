import csv
import hmac
import json
import socket
import threading
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
from secrets import token_hex
from time import sleep
from types import SimpleNamespace
from urllib.parse import urlencode

import pytest
import uvicorn

import app
from seed import connect


class LocalClient:
    def __init__(self, port):
        self.port = port

    def get(self, url, headers=None, params=None):
        return self.request("GET", url, headers, params=params)

    def post(self, url, headers=None, json=None):
        return self.request("POST", url, headers, body=json)

    def request(self, method, url, headers, params=None, body=None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            if params:
                url += "?" + urlencode(params)
            conn.request(
                method,
                url,
                json.dumps(body) if body else None,
                {"Content-Type": "application/json", **(headers or {})},
            )
            resp = conn.getresponse()
            text = resp.read().decode()
            return SimpleNamespace(
                status_code=resp.status, text=text, json=lambda: json.loads(text)
            )
        finally:
            conn.close()


@pytest.fixture(scope="module")
def client():
    schema = "test_" + token_hex(6)
    with connect() as db:
        db.run(f"CREATE SCHEMA {schema}")

    @contextmanager
    def isolated():
        with connect() as db:
            db.run(f"SET search_path TO {schema}")
            yield db

    app.connect = isolated
    try:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            server = uvicorn.Server(uvicorn.Config(app.app, log_level="error"))
            thread = threading.Thread(
                target=server.run, kwargs={"sockets": [sock]}, daemon=True
            )
            thread.start()
            try:
                for _ in range(200):
                    if server.started:
                        break
                    sleep(0.05)
                assert server.started
                yield LocalClient(sock.getsockname()[1])
            finally:
                server.should_exit = True
                thread.join(5)
    finally:
        app.connect = connect
        with connect() as db:
            db.run(f"DROP SCHEMA {schema} CASCADE")


def auth(c, role="editor"):
    return {"Authorization": "Bearer " + c.post("/api/v1/demo/" + role).json()["token"]}


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"city": "Bay"},
        {"station": "Park"},
        {"channel": "QR"},
        {"start": 4, "end_day": 5},
        {
            "channel": "Social",
            "city": "Glen",
            "station": "Lake",
            "start": 7,
            "end_day": 9,
        },
        {"city": "Bay", "station": "Lake"},
    ],
)
def test_metrics(client, params):
    f = app.Scope(**params).model_dump()
    with app.connect() as db:
        assert db.run("SELECT count(*) FROM events")[0][0] == 18903
        values = db.run(Path("verify.sql").read_text(), **f)[0]
        result = app.report(db, f)
    resp = client.get("/api/v1/overview", params=params, headers=auth(client))
    assert resp.status_code == 200 and resp.json() == json.loads(json.dumps(result))
    assert list(result["metrics"].values()) == values
    assert all(a >= b for a, b in zip(result["funnel"], result["funnel"][1:]))
    assert sum(r[2] for r in result["channels"]) == values[-1]
    assert sum(r[1] for r in result["stations"]) == values[-1]
    assert result["qa"]["sampled"] <= values[0] and len(result["peaks"]) == 24
    if not values[0]:
        assert max(result["peaks"]) == 0
    for k in [
        "name",
        "phone",
        "sid",
        "token",
        "candidate",
        "birth",
        "address",
        "email",
        "private",
    ]:
        assert k not in resp.text.lower()


@pytest.mark.parametrize(
    "params",
    [
        {"phone": "private"},
        {"city": "private"},
        {"start": "private"},
        {"include": "name_token"},
        {"end_day": 15},
        {"start": 3, "end_day": 1},
    ],
)
def test_no_reflection(client, params):
    r = client.get("/api/v1/overview", params=params, headers=auth(client))
    assert r.status_code == 422 and set(r.json()) == {"code", "message"}
    assert "private" not in r.text and "token" not in r.text


def test_auth_and_schema(client):
    assert client.get("/api/v1/overview").status_code == 401
    assert (
        client.get(
            "/api/v1/overview", headers={"Authorization": "Bearer invalid"}
        ).status_code
        == 401
    )
    assert "/api/v1/policy" in client.get("/openapi.json").json()["paths"]


def test_review(client):
    a, b = auth(client), auth(client, "reviewer")
    base = "/api/v1/policy"
    draft = {"days": 60, "version": 1}
    assert client.post("/api/v1/draft", json=draft, headers=b).status_code == 403
    i = client.post("/api/v1/draft", json=draft, headers=a).json()["draft"]
    assert client.post("/api/v1/draft", json=draft, headers=a).status_code == 409
    url = f"{base}/{i}/publish"
    assert client.post(url, headers=a).status_code == 403
    old = client.get(base, headers=b).json()
    assert old["published"]["version"] == 1 and old["history"][0][1:3] == [30, 60]
    config = client.post(url, headers=b).json()
    assert config["fields"]["phone_token"]["retention_days"] == 60
    assert client.post(url, headers=b).status_code == 409
    restored = client.post(base + "/1/rollback", headers=b).json()
    assert restored["fields"] == old["published"]["fields"] and restored["version"] > i
    with app.connect() as db:
        out = db.run("SELECT payload,signature FROM outbox ORDER BY version")
        assert len(out) == 2
        for payload, s in out:
            assert hmac.compare_digest(
                s, hmac.digest(app.signing, payload.encode(), "sha256").hex()
            )
            field = json.loads(payload)["fields"]["phone_token"]
            assert field["llm_visible"] is False and field["send_to_model"] is False


def test_export(client):
    h = auth(client)
    rows = list(
        csv.reader(
            client.post("/api/v1/export?station=Park", headers=h).text.splitlines()
        )
    )
    i, user, f, _ = client.get("/api/v1/exports", headers=h).json()[0]
    assert len(rows) == 9 and json.loads(f)["station"] == "Park"
    assert all(row[0] == f"RELAY / SYNTHETIC / {user} / {i}" for row in rows[1:])
