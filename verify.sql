-- Independent cohort calculation from the raw event ledger. Rates are basis points.
WITH c AS (
 SELECT *, EXISTS(SELECT FROM events e WHERE e.sid=s.sid AND kind='ai.replied') ai,
 EXISTS(SELECT FROM events e WHERE e.sid=s.sid AND kind='candidate.completed') completed,
 EXISTS(SELECT FROM events e WHERE e.sid=s.sid AND kind='booking.created')
 AND NOT EXISTS(SELECT FROM events e WHERE e.sid=s.sid AND kind='booking.cancelled') booked,
 EXISTS(SELECT FROM events e WHERE e.sid=s.sid AND kind='booking.done') attended,
 EXISTS(SELECT FROM events e WHERE e.sid=s.sid AND kind='handoff.requested') handoff,
 EXISTS(SELECT FROM events e WHERE e.sid=s.sid AND kind='candidate.hired') hired
 FROM sessions s WHERE day BETWEEN :start AND :end_day
 AND (:channel='' OR channel=:channel) AND (:station='' OR station=:station)
 AND (:city='' OR city=:city)
)
SELECT count(*),round(10000*avg(ai::int)),round(10000*avg(completed::int)),
round(avg(reply) FILTER (WHERE ai)),percentile_disc(0.95) WITHIN GROUP (ORDER BY reply) FILTER (WHERE ai),
round(10000.0*count(*) FILTER (WHERE attended)/nullif(count(*) FILTER (WHERE booked),0)),
round(10000*avg(handoff::int)),count(*) FILTER (WHERE hired) FROM c;
