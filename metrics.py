from collections import Counter, defaultdict
from math import ceil

from seed import STATIONS


def ratio(a, b, scale=10000):
    return (2 * a * scale + b) // (2 * b) if b else None


def report(db, filters):
    rows = db.run(
        """
    SELECT day,channel,station,t0,t1,reply,sampled,violation,gap,string_agg(kind, ',')
    FROM sessions JOIN events USING(sid)
    WHERE day BETWEEN :start AND :end_day
    AND (channel=:channel OR :channel='') AND (station=:station OR :station='')
    AND (city=:city OR :city='') GROUP BY sessions.sid
    """,
        **filters,
    )
    channels = defaultdict(Counter)
    hires = Counter()
    gaps = Counter()
    counts = Counter()
    changes = defaultdict(Counter)
    times = []
    for day, ch, station, t0, t1, reply, sampled, violation, gap, flags in rows:
        kinds = flags.split(",")
        counts.update(kinds)
        if "ai.replied" in kinds:
            times.append(reply)
        channels[ch]["intake"] += 1
        if "candidate.hired" in kinds:
            channels[ch]["hired"] += 1
            hires[station] += 1
        counts["sampled"] += sampled
        counts["violations"] += violation
        if gap:
            gaps[gap] += 1
        changes[day][t0] += 1
        changes[day][t1] -= 1
    peaks = [0] * 24
    for deltas in changes.values():
        active = 0
        for minute in range(1440):
            active += deltas[minute]
            peaks[minute // 60] = max(peaks[minute // 60], active)
    times.sort()
    n = counts["candidate.created"]
    booked = counts["booking.created"] - counts["booking.cancelled"]
    attended = counts["booking.done"]
    completed = counts["candidate.completed"]
    hired = counts["candidate.hired"]
    metrics = dict(
        intake=n,
        ai_bp=ratio(len(times), n),
        complete_bp=ratio(completed, n),
        mean_ms=ratio(sum(times), len(times), 1),
        p95_ms=times[ceil(len(times) * 0.95) - 1] if times else None,
        attendance_bp=ratio(attended, booked),
        handoff_bp=ratio(counts["handoff.requested"], n),
        hired=hired,
    )
    return dict(
        metrics=metrics,
        funnel=[n, completed, booked, attended, hired],
        peaks=peaks,
        capacity=18,
        channels=[
            [k, v["intake"], v["hired"], ratio(v["hired"], v["intake"])]
            for k, v in sorted(channels.items())
        ],
        stations=[
            [s, hires[s], q, max(0, q - hires[s])]
            for s, (city, q) in STATIONS.items()
            if filters["station"] in ("", s) and filters["city"] in ("", city)
        ],
        qa=dict(
            sampled=counts["sampled"],
            violations=counts["violations"],
            gaps=sorted(gaps.items(), key=lambda x: (-x[1], x[0])),
        ),
    )
