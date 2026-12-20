import csv
import hmac
import io
import json
import secrets
import time
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import jwt
import redis
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.security import HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from metrics import report
from seed import CHANNELS, STATIONS, connect, seed

key = secrets.token_bytes(32)
signing = secrets.token_bytes(32)
cache = redis.Redis(host="cache", socket_timeout=3)
prefix = "/api/v1"


@asynccontextmanager
async def lifespan(app):
    with connect() as db:
        seed(db)
    cache.ping()
    yield


app = FastAPI(title="Relay | Synthetic intake lab", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def invalid(request, error):
    return JSONResponse(dict(code=422, message="Invalid request"), 422)


@app.exception_handler(HTTPException)
async def blocked(request, error):
    return JSONResponse(
        dict(code=error.status_code, message=error.detail), error.status_code
    )


@app.post(prefix + "/demo/{role}")
def demo(role: Literal["editor", "reviewer"]):
    return {
        "token": jwt.encode(
            {"sub": role, "exp": int(time.time()) + 3600}, key, algorithm="HS256"
        )
    }


def actor(auth=Depends(HTTPBearer(auto_error=False))):
    if auth:
        try:
            return jwt.decode(auth.credentials, key, algorithms=["HS256"])["sub"]
        except jwt.InvalidTokenError:
            pass
    raise HTTPException(401, "Sign in to the demo again")


Staff = Annotated[str, Depends(actor)]


class Scope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: int = Field(1, ge=1, le=14)
    end_day: int = Field(14, ge=1, le=14)
    city: str = ""
    channel: str = ""
    station: str = ""


def scope(q: Annotated[Scope, Query()]):
    if (
        q.start > q.end_day
        or q.city not in {"", "Bay", "Glen"}
        or q.channel not in ["", *CHANNELS]
        or q.station not in ["", *STATIONS]
    ):
        raise HTTPException(422, "Invalid cohort")
    return q.model_dump()


def load(db, f):
    k = "relay:v1:" + json.dumps(f, sort_keys=True)
    cached = cache.get(k)
    if cached:
        return json.loads(cached)
    result = report(db, f)
    cache.setex(k, 60, json.dumps(result))
    return result


@app.get(prefix + "/overview")
def overview(user: Staff, f=Depends(scope)):
    with connect() as db:
        return load(db, f)


@app.post(prefix + "/export")
def export(user: Staff, f=Depends(scope)):
    with connect() as db:
        data = load(db, f)
        eid = db.run(
            "INSERT INTO exports(actor,filters) VALUES(:u,:f) RETURNING id",
            u=user,
            f=json.dumps(f),
        )[0][0]
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Watermark", "Metric", "Value"])
    for k, v in data["metrics"].items():
        writer.writerow([f"RELAY / SYNTHETIC / {user} / {eid}", k, v])
    return Response(
        out.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=relay.csv"},
    )


@app.get(prefix + "/exports")
def exports(user: Staff):
    with connect() as db:
        return db.run(
            "SELECT id,actor,filters,created FROM exports ORDER BY id DESC LIMIT 50"
        )


def config(v, days):
    return dict(
        version=v,
        fields={
            "phone_token": {
                "level": "L3",
                "required": True,
                "retention_days": days,
                "llm_visible": False,
                "send_to_model": False,
            },
            "job_type": {"level": "L1", "llm_visible": True, "send_to_model": True},
        },
    )


def current(db):
    return db.run(
        "SELECT id,days FROM policy WHERE reviewer IS NOT NULL ORDER BY id DESC LIMIT 1"
    )[0]


@app.get(prefix + "/policy")
def policy(user: Staff):
    with connect() as db:
        history = db.run("""SELECT a.id,b.days,a.days,a.author,a.reviewer,a.restored_from
          FROM policy a LEFT JOIN policy b ON b.id=a.parent ORDER BY a.id DESC""")
        return {"published": config(*current(db)), "history": history}


class Draft(BaseModel):
    days: int = Field(ge=1, le=365)
    version: int


@app.post(prefix + "/draft")
def draft(user: Staff, change: Draft):
    if user != "editor":
        raise HTTPException(403, "Editor required")
    with connect() as db:
        db.run("BEGIN")
        db.run("LOCK TABLE policy IN EXCLUSIVE MODE")
        v, days = current(db)
        if (
            v != change.version
            or change.days == days
            or db.run("SELECT 1 FROM policy WHERE reviewer IS NULL")
        ):
            raise HTTPException(409, "Refresh or choose a different retention period")
        new = db.run(
            "INSERT INTO policy(days,author,parent) VALUES(:n,:a,:v) RETURNING id",
            n=change.days,
            a=user,
            v=v,
        )[0][0]
        db.run("COMMIT")
        return {"draft": new}


@app.post(prefix + "/policy/{version}/{action}")
def publish(user: Staff, version: int, action: Literal["publish", "rollback"]):
    if user != "reviewer":
        raise HTTPException(403, "Independent reviewer required")
    with connect() as db:
        db.run("BEGIN")
        db.run("LOCK TABLE policy IN EXCLUSIVE MODE")
        rows = db.run(
            "SELECT days,author,reviewer,parent FROM policy WHERE id=:v", v=version
        )
        if not rows:
            raise HTTPException(404, "Unknown version")
        days, author, reviewer, parent = rows[0]
        v, _ = current(db)
        if user == author:
            raise HTTPException(403, "Self-approval blocked")
        if action == "publish":
            if reviewer or parent != v:
                raise HTTPException(409, "Stale draft")
            db.run("UPDATE policy SET reviewer=:r WHERE id=:v", r=user, v=version)
        else:
            if (
                not reviewer
                or version == v
                or db.run("SELECT 1 FROM policy WHERE reviewer IS NULL")
            ):
                raise HTTPException(
                    409,
                    "Only earlier approved versions with no open draft can be restored",
                )
            version = db.run(
                """INSERT INTO policy(days,author,reviewer,parent,restored_from)
             VALUES(:n,:a,:r,:v,:s) RETURNING id""",
                n=days,
                a=author,
                r=user,
                v=v,
                s=version,
            )[0][0]
        result = config(version, days)
        payload = json.dumps(result, sort_keys=True)
        sig = hmac.digest(signing, payload.encode(), "sha256").hex()
        db.run("INSERT INTO outbox VALUES(:v,:p,:s)", v=version, p=payload, s=sig)
        db.run("COMMIT")
        return result


app.mount("/", StaticFiles(directory="static", html=True))
