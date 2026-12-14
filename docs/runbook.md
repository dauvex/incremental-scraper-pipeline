# Runbook

## When `empty_result` fires

1. Open the page by hand in a normal browser. Does the table still exist?
2. If the layout changed, update `--table-id` or the header names — `parse.py`
   matches header text, so a rename is a config change, not a code change.
3. If the page is now JS-rendered, the fixture route will not help: switch the
   fetcher to a headless browser and keep `parse_table()` as-is.

## When `high_error_rate` fires

- Check for 429s in the `errors` table. Back off or reduce frequency first; do not
  raise concurrency.
- If it is 5xx, it is usually the target; retry later, keep the run recorded.

## When `no_rows_touched` fires

Parsed rows exist but every fingerprint matched an existing record. That is either
a genuinely unchanged page (fine, ignore) or a field mapping bug where `title`
always resolves to the same value (not fine — inspect the parsed dict).

## Verifying state

```sql
SELECT source, COUNT(*), MIN(first_seen), MAX(last_seen) FROM items GROUP BY source;
SELECT run_id, fetched, inserted, updated, errors, status FROM runs ORDER BY started_at DESC LIMIT 10;
```

## Recovery

The store is append-only per item; a bad run only adds rows. To rebuild from a
clean state, delete `build/scraper.db` and re-run — the fixture demo is fully
reproducible.
