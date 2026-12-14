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

- Python 3.10+, stdlib only (`urllib`, `html.parser`, `sqlite3`, `hashlib`, `unittest`)
- Production swap: `httpx` + `tenacity` for the fetcher, `selectolax`/`playwright`
  for JS-heavy pages — the interfaces in `scraper/fetch.py` and `scraper/parse.py`
  stay the same
- SQLite as the state store; the schema ports directly to Postgres

## Quickstart

```bash
python -m scraper.cli --site demo          # runs against fixtures/sample.html
python -m scraper.cli --report --limit 5   # run history and price movements
python -m unittest discover -s tests -v    # 52 tests, no network
```

Second run prints `inserted=0 updated=5`, which is the idempotency proof.

Expected output:

```
run 2026-12-14T14-02-40-447  fetched=5 inserted=5 updated=0 errors=0 status=ok
alerts: none
```

## Layout

| Path | Purpose |
|---|---|
| `config/sites.json` | each site's url or fixture, table id, field map, rate, alert thresholds |
| `scraper/config.py` | settings loader and validation |
| `scraper/fetch.py` | HTTP with retry on 429/5xx and exponential backoff |
| `scraper/parse.py` | `html.parser`-based table extraction, field mapping, price parsing |
| `scraper/dedupe.py` | normalise + sha256 fingerprint |
| `scraper/store.py` | `items`, `runs`, `errors`, `price_history` tables and upserts |
| `scraper/history.py` | recent runs, price movements, item snapshots |
| `scraper/alert.py` | rule engine, four rules plus `price_drop`, console/webhook emitter |
| `scraper/politeness.py` | token-bucket rate limiter and robots.txt parsing |
| `scraper/report.py` | digest, Markdown and CSV rendering |
| `scraper/cli.py` | `--site` for config runs, `--report` for the digest |
| `fixtures/sample.html` | 5-row table used by the demo and tests |
| `docs/runbook.md` | what to check when alerts fire |
| `tests/` | 52 tests: config, fetcher, parser, store, alerts, politeness, reports |

## Alert rules

| Rule | Trigger | Why |
|---|---|---|
| `empty_result` | fetched = 0 | selector broke or page blocked |
| `high_error_rate` | errors / fetched > 0.2 | partial outage, rate limiting |
| `no_rows_touched` | inserted = 0 and updated = 0 after a non-trivial fetch | silent regression, field map drift |
| `run_failed` | exception escaped the run | anything unexpected |
| `price_drop` | a recorded change moves more than 15% | a supplier edit, or a parsing bug |

Thresholds live in the `alerts` block of `config/sites.json`.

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
