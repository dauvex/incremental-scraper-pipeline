# Changelog

## 0.2.0 - 2026-12-14

Sites became configuration, prices became history, and the suite grew from 8 to
52 tests.

- **Config.** `config/sites.json` holds each site's url or fixture, table id,
  field map, per-site rate and timeout. `scraper/config.py` validates it and
  names the configured sites when a lookup misses.
- **Field mapping.** `parse.apply_field_map` renames columns from config, so a
  site with `product` / `unit_price` headers needs no code change.
- **Price history.** `price_history` records every change with the old and new
  value. `history.price_changes` returns them with the percentage move.
- **Politeness.** `scraper/politeness.py` adds a token-bucket limiter and a
  robots.txt parser (longest matching prefix wins, crawl-delay honoured), both
  testable with an injected clock.
- **Alerts.** Thresholds moved into `AlertPolicy`; a new `price_drop` rule fires
  when a movement exceeds `price_drop_pct`. Existing `evaluate(run)` calls still
  behave the same.
- **Reports.** `python -m scraper.cli --report` prints a digest: counts, recent
  runs, and the latest price movements. Markdown and CSV builders live in
  `scraper/report.py`.
- **Price parsing.** Handles `$1,299.00`, `€12,50` and `1.299,00 EUR` by looking
  at which separator comes last.
- **CLI.** `--site`, `--config`, `--rate` and `--report` added; explicit
  `--fixture` / `--url` still work.
- **CI.** Byte-compile, tests, a fixture run and a report on Python 3.10-3.12.

## 0.1.0 - 2026-12-13

First public cut: retry with backoff, table parsing, sha256 fingerprint dedupe,
SQLite state store, four alert rules, console and webhook emitters.