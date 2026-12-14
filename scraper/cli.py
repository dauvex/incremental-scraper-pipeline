"""Run one scrape cycle.

    python -m scraper.cli --source demo --fixture fixtures/sample.html
    python -m scraper.cli --source live --url https://example.com/prices --table-id prices
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import alert, dedupe, fetch, parse, store

ROOT = Path(__file__).resolve().parents[1]


def run(source: str, *, url: str | None, fixture: str | None, db: str,
        table_id: str | None = None) -> dict:
    run_id = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S-%f")[:-3]
    conn = store.connect(db)
    store.start_run(conn, run_id, source)

    counters = {"fetched": 0, "inserted": 0, "updated": 0, "errors": 0, "status": "ok"}
    try:
        if fixture:
            html = Path(fixture).read_text(encoding="utf-8")
        else:
            html = fetch.fetch(url)
        rows = parse.parse_table(html, table_id)
        counters["fetched"] = len(rows)
        for row in rows:
            title = row.get("name") or row.get("title") or next(iter(row.values()), "")
            price = parse.to_price(row.get("price", ""))
            fp = dedupe.fingerprint(source, title, price)
            outcome = store.upsert_item(conn, fp, source, title, price, run_id)
            counters[outcome] += 1
    except Exception as exc:  # noqa: BLE001
        counters["status"] = "failed"
        counters["error"] = str(exc)
        store.log_error(conn, run_id, str(exc), url)
    finally:
        store.finish_run(conn, run_id, **counters)
        conn.commit()

    messages = alert.evaluate({**counters, "run_id": run_id})
    print(f"run {run_id}  fetched={counters['fetched']} inserted={counters['inserted']} "
          f"updated={counters['updated']} errors={counters['errors']} status={counters['status']}")
    if messages:
        alert.emit(messages)
    else:
        print("alerts: none")
    return {**counters, "run_id": run_id, "alerts": messages}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Incremental scraper pipeline")
    parser.add_argument("--source", default="demo")
    parser.add_argument("--url")
    parser.add_argument("--fixture")
    parser.add_argument("--table-id", default=None)
    parser.add_argument("--db", default=str(ROOT / "build" / "scraper.db"))
    parser.add_argument("--webhook", default=None)
    args = parser.parse_args(argv)
    if not args.url and not args.fixture:
        parser.error("pass --fixture or --url")
    result = run(args.source, url=args.url, fixture=args.fixture, db=args.db, table_id=args.table_id)
    if args.webhook and result["alerts"]:
        alert.emit(result["alerts"], args.webhook)
    return 1 if result["status"] != "ok" else 0


if __name__ == "__main__":
    sys.exit(main())
