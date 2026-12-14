# Incremental scraper pipeline — fetch, parse, dedupe, alert

**Problem.** Price and listing pages change daily. Running a scrape by hand means
re-downloading everything, writing duplicate rows, and finding out the site changed
layout only after a report looks wrong.

**What this repo does.** Fetches a page with retry and exponential backoff, parses a
configurable table, stores only *new* rows by content fingerprint, records every run
and error, and raises an alert when a run looks wrong (zero rows, high error rate,
or a sudden drop in inserts). Runs offline against a fixture, so the demo needs no
network and no credentials.

## Architecture

![Fetch with backoff, parse, fingerprint, upsert, run log, alert rules](assets/architecture.svg)

```
source URL / fixture ─► fetch (retry, backoff, UA) ─► parse (HTML table)
                                                          │
                                     fingerprint (normalise + sha256)
                                                          │
                              ┌───────────────────────────┴──────────┐
                              ▼                                      ▼
                     new  → insert                     seen → update last_seen/price
                              └──────────► runs + errors tables ──────┘
                                                    │
                                          alert rules ─► console / webhook
```

## Stack

- Python 3.11+, stdlib only (`urllib`, `html.parser`, `sqlite3`, `hashlib`, `unittest`)
- Production swap: `httpx` + `tenacity` for the fetcher, `selectolax`/`playwright`
  for JS-heavy pages — the interfaces in `scraper/fetch.py` and `scraper/parse.py`
  stay the same
- SQLite as the state store; the schema ports directly to Postgres

## Quickstart

```bash
python -m scraper.cli --source demo --fixture fixtures/sample.html
python -m unittest discover -s tests -v
```

Second run prints `inserted=0 updated=5` — that is the idempotency proof.

Expected output:

```
run 2026-12-13T10-20-31  fetched=5 inserted=5 errors=0 status=ok
alerts: none
```

## Layout

| Path | Purpose |
|---|---|
| `scraper/fetch.py` | HTTP with retry on 429/5xx and exponential backoff |
| `scraper/parse.py` | `html.parser`-based table extraction (no regex on HTML) |
| `scraper/dedupe.py` | normalise + sha256 fingerprint |
| `scraper/store.py` | `items`, `runs`, `errors` tables and upserts |
| `scraper/alert.py` | rule engine + console/webhook emitter |
| `scraper/cli.py` | `--fixture` for tests, `--url` for live runs |
| `fixtures/sample.html` | 5-row table used by the demo and tests |
| `docs/runbook.md` | what to check when alerts fire |

## Alert rules

| Rule | Trigger | Why |
|---|---|---|
| `empty_result` | fetched = 0 | selector broke or page blocked |
| `high_error_rate` | errors / fetched > 0.2 | partial outage, rate limiting |
| `no_new_rows` | inserted = 0 while fetched > 0 and it is the first run of the day | silent regression |
| `run_failed` | exception escaped the run | anything unexpected |

Alerts print to stdout by default. Pass `--webhook https://...` to POST a JSON
body to Slack/DingTalk/Feishu-style endpoints; no secret is stored in the repo.

## Limitations

- Single process, no distributed queue; concurrency is out of scope for the demo.
- Parsing targets `<table>` layouts only. Card/div layouts need a selector config
  (documented in `parse.py`) or a headless browser.
- No proxy rotation or anti-bot handling — deliberately out of scope; use a
  compliant source or the official API.
- Respect `robots.txt` and the target's terms; this repo throttles to one request
  per run by design.

## License

Source-available under the [PolyForm Noncommercial License 1.0.0](LICENSE.md).
You may read, run, study and modify this code for any noncommercial purpose.

**Commercial use** — deploying it inside a company's production system, shipping it
as part of paid delivery, or reselling it — requires a separate written license.
To discuss commercial licensing, open an issue here or reach the maintainer through
https://github.com/dauvex.

Required Notice: Copyright (c) 2026 Dauvex. All rights not expressly granted are reserved.
