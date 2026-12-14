# Working on this repo

```bash
git clone https://github.com/dauvex/incremental-scraper-pipeline
cd incremental-scraper-pipeline
python -m scraper.cli --site demo        # runs against fixtures/sample.html
python -m unittest discover -s tests -v  # 52 tests, no network
```

Python 3.10 or newer, standard library only. The demo never touches the network,
which is why the tests run in under a second and why CI needs no secrets.

## Where things live

| You are changing | File |
|---|---|
| which sites exist, selectors, field names, rate | `config/sites.json` |
| retry policy | `scraper/fetch.py` |
| table extraction and price parsing | `scraper/parse.py` |
| dedupe key | `scraper/dedupe.py` |
| schema, upserts, price history | `scraper/store.py` |
| what counts as an alert | `scraper/alert.py` + the `alerts` block in the config |
| rate limiting and robots rules | `scraper/politeness.py` |
| run and price reports | `scraper/history.py`, `scraper/report.py` |

## Adding a site

1. Add an entry to `sites` in `config/sites.json`. Use `fixture` for something you
   can test offline, `url` for a live page.
2. Map the columns once: `"field_map": {"title": "product", "price": "unit_price"}`.
   The parser keeps the other columns under their original names, so a partial map
   is a valid first step.
3. Run `python -m scraper.cli --site <name>` and check `fetched` is what you expect.
   `fetched=0` with a 200 response means the table id or the header row changed.
4. Lower `requests_per_second` before pointing this at anything real. The default
   is one request per second and the limiter is a token bucket, not a suggestion.

## Adding an alert rule

Write a branch in `alert.evaluate` that appends a `name: detail` string, add the
threshold to `AlertPolicy`, and cover it in `tests/test_parse_report.py`. Every
message starts with a machine-readable rule name so a webhook consumer can route
on the prefix.

## Testing notes

- `tests/test_politeness.py` uses a fake clock; nothing sleeps.
- `tests/test_history.py` builds a real SQLite file in a temp directory rather
  than mocking the store, because the interesting bugs are in the SQL.
- If you add a table, add it to `DDL` in `store.py`; existing databases are
  migrated by `IF NOT EXISTS`, not by a migration script.

## Style

- `unittest`, not `pytest`, so the suite runs with no install.
- No regex over HTML. `html.parser` is the extractor; selectors are ids today,
  and the swap point for CSS selectors is `parse.parse_table`.
- One module per concern. If a change touches fetch and store, it is probably two
  commits.

## What this repo deliberately does not do

No proxy rotation, no CAPTCHA solving, no browser fingerprint spoofing. It reads
pages that permit reading, at a rate the site asks for. If a target needs more
than that, the answer is their API or a licensing conversation, not a bigger
scraper.