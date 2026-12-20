"""Deterministic, aggregate-only event fixture for a fictional two-city network."""

import os
from contextlib import contextmanager
from random import Random

from pg8000.native import Connection

STATIONS = {
    "Pier": ("Bay", 195),
    "Harbor": ("Bay", 230),
    "Park": ("Glen", 220),
    "Lake": ("Glen", 198),
}
CHANNELS = ["QR", "Referral", "Social", "Walk-in"]


@contextmanager
def connect():
    db = Connection("postgres", host="db", password=os.environ["DB_PASSWORD"])
    try:
        yield db
    finally:
        db.close()


def generate():
    rng = Random(1805)
    for sid in range(4800):
        day = rng.randint(1, 14)
        station = rng.choice(list(STATIONS))
        channel = rng.choices(CHANNELS, [39, 23, 28, 10])[0]
        start = int(
            rng.triangular(330, 1125, 645)
            if rng.random() < 0.55
            else rng.triangular(680, 1370, 1100)
        )
        duration = rng.randint(6, 38)
        reply = rng.randint(260, 2600) if rng.random() < 0.92 else None
        sample = rng.random() < 0.16 and reply is not None
        gap = (
            rng.choice(["Insurance", "Shift hours", "Equipment"])
            if sample and rng.random() < 0.21
            else None
        )
        flags = ["candidate.created"]
        if reply:
            flags.append("ai.replied")
        if rng.random() < (0.85 if channel == "Referral" else 0.71):
            flags.append("candidate.completed")
            if rng.random() < 0.68:
                flags.append("booking.created")
                if rng.random() < 0.09:
                    flags.append("booking.cancelled")
                elif rng.random() < 0.81:
                    flags.append("booking.done")
                    if rng.random() < 0.51:
                        flags.append("candidate.hired")
        if not reply or rng.random() < 0.07:
            flags.append("handoff.requested")
        yield (
            (
                sid,
                day,
                channel,
                station,
                STATIONS[station][0],
                start,
                start + duration,
                reply,
                sample,
                sample and rng.random() < 0.042,
                gap,
            ),
            flags,
        )


def seed(db):
    db.run("BEGIN")
    db.run(
        "CREATE TABLE IF NOT EXISTS sessions(sid int primary key, day int, channel text, station text, city text, t0 int,t1 int,reply int,sampled bool,violation bool,gap text)"
    )
    db.run(
        "CREATE TABLE IF NOT EXISTS events(sid int references sessions, kind text,primary key(sid,kind))"
    )
    db.run(
        "CREATE TABLE IF NOT EXISTS exports(id serial primary key, actor text, filters text, created timestamptz default now())"
    )
    db.run(
        "CREATE TABLE IF NOT EXISTS policy(id serial primary key, days int, author text, reviewer text, parent int, restored_from int)"
    )
    db.run(
        "CREATE TABLE IF NOT EXISTS outbox(version int primary key, payload text, signature text)"
    )
    if not db.run("SELECT 1 FROM policy LIMIT 1"):
        db.run(
            "INSERT INTO policy(days,author,reviewer) VALUES (30,'fixture','fixture-review')"
        )
    if not db.run("SELECT 1 FROM sessions LIMIT 1"):
        from io import StringIO

        sessions, events = StringIO(), StringIO()
        for row, kinds in generate():
            sessions.write(
                "\t".join(str(x) if x is not None else r"\N" for x in row) + "\n"
            )
            for k in kinds:
                events.write(f"{row[0]}\t{k}\n")
        for table, data in [("sessions", sessions), ("events", events)]:
            data.seek(0)
            db.run(f"COPY {table} FROM STDIN", stream=data)
    db.run("COMMIT")


if __name__ == "__main__":
    with connect() as db:
        seed(db)
        print(db.run("SELECT count(*) FROM events"))
