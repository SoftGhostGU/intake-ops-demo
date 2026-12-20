# Relay · Recruitment operations

A runnable, synthetic demonstration of a recruiting funnel and a two-person configuration review. A recruiter can trace a shortfall to a station or channel, check load against capacity and export only the aggregate figures. This prototype contains no applicant records or external model calls.

![Recruitment overview](overview.png)

## Run it locally

From this directory with Docker Compose v2 or later, run the following command. The first build downloads images and dependencies.

```sh
docker compose up --build -d
```

Open [Relay](http://127.0.0.1:18765) or the [OpenAPI schema](http://127.0.0.1:18765/openapi.json). Only the web port binds to loopback. Use `docker compose down` to stop the demo.

## Verify the sample

```sh
docker compose exec -T app pytest -q -p no:cacheprovider
```

The suite starts its own local HTTP server in the app container and seeds a temporary PostgreSQL schema. The test run produced **16 passed**. No account or external service is required. For the captured results see [verification](verification.md).

1. On Overview, filter to Referral. Intake changes from 4,800 to 1,117. Try Bay and Harbor, then narrow the dates. The same request updates all five panels.
2. Select Export CSV. Match the watermark on each row to the actor and ID in Export log. The log records the actual filters.
3. Open Field policy as Editor. Change retention from 30 to 60 days and submit. The live policy is unchanged. The editor cannot publish even by calling the endpoint directly.
4. Switch to Reviewer. Compare the days, publish, then restore v1. Restoration creates a new version. The phone token stays excluded from the model in each published JSON document.

![Policy review](review.png)

## Calculation rules

The fixture covers 1–14 December 2026 UTC. The generator in `seed.py` loads 18,903 events on first startup. One synthetic session represents one intake. Each event kind occurs at most once per session. An intake stays in its original cohort. AI coverage, registration completion and handoff rates use intake as denominator. Attendance uses uncancelled bookings. Response times use AI replies only. The 95th percentile uses nearest rank. Rates are integer basis points, durations are milliseconds and undefined ratios return null.

Each peak is the maximum number of overlapping half-open session intervals within an hour across the selected days. The chart compares these peaks with a fixed service limit of 18. Station shortfall compares selected hires with the fixed station target. A partial cohort can show a larger gap. Quality checks count sampled replies, violations and missing knowledge topics.

## Technical boundaries

Python 3.12, FastAPI, pg8000, PostgreSQL 16, Valkey 7.2, PyJWT, React and Ant Design. The application uses a fixed synthetic snapshot and a 60-second aggregate cache. The demo role switch simulates two separate staff JWT subjects. Authentication, keys and sample database settings are for local testing only. Do not expose this demo or load personal data.

The policy editor illustrates one field. Publication writes a signed outbox record atomically. External webhook delivery, live identity integration, general field and flow editing, knowledge uploads, station and user administration, and spreadsheet export are outside this sample. No client-specific material is included.
