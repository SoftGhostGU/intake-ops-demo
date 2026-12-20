# Verification record

Run `docker compose up --build -d`, then `docker compose exec -T app pytest -q -p no:cacheprovider`. The recorded run passed 16 tests. The test module opens a real HTTP listener, regenerates the fixture and compares the API with PostgreSQL. The SQL uses correlated existence checks, aggregate functions and percentile_disc. The API uses a separate event reducer and a sorted response-time vector.

| Full synthetic cohort | Expected from verify.sql | Observed via API |
|---|---:|---:|
| Intake | 4,800 | 4,800 |
| AI coverage | 92.21% | 92.21% |
| Registration complete | 75.13% | 75.13% |
| Mean / P95 reply in ms | 1,430 / 2,483 | 1,430 / 2,483 |
| Attendance | 79.86% | 79.86% |
| Handoff requests | 14.56% | 14.56% |
| Hires | 871 | 871 |

Seven comparisons cover all data, single filters, a combined cohort and a deliberately empty intersection. The default funnel is 4,800 → 3,606 → 2,239 → 1,788 → 871. The peak load is 21. Harbor has 189 hires against 230 positions.

The suite checks malformed and unrecognized inputs, non-reflection of submitted strings, aggregate response keys, missing and invalid authentication, draft conflict, author denial, independent publication, stale publication, restoration, the model exclusion flag, signed outbox entries, and export watermark-to-log matching.

A browser run at 1440 and 390 CSS pixels verified page width, then filtered Referral, downloaded relay.csv, checked the export log and exercised the 30 → 60 → 30 day policy transition.
