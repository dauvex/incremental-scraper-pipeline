"""Run one scrape cycle.

    python -m scraper.cli --site demo
    python -m scraper.cli --source demo --fixture fixtures/sample.html --table-id prices
    python -m scraper.cli --report --limit 5

`--site` reads everything (url or fixture, table id, field map, rate) from
`config/sites.json`. The explicit flags still work for one-off runs.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import alert, dedupe, fetch, parse, politeness, report, store
from .config import SiteConfig, load_settings

ROOT = Path(__file__).resolve().parents[1]


def _changes_for_run(conn, run_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT i.title, h.old_price, h.new_price FROM price_history h "
        "JOIN items i ON i.id = h.item_id WHERE h.run_id = ? AND h.old_price IS NOT NULL",
        (run_id,),
    ).fetchall()
    out = []
    for title, old, new in rows:
        pct = (new - old) / old * 100.0 if old else 0.0
        out.append({"title": title, "old": old, "new": new, "pct": round(pct, 2)})
    return out


def run(
    source: str,
    *,
    url: str | None,
    fixture: str | None,
    db: str | None,
    table_id: str | None = None,
    site: SiteConfig | None = None,
    field_map: dict[str, str] | None = None,
    policy=None,
    limiter=None,
    quiet: bool = False,
) -> dict:
    settings = load_settings()
    db = db or str(settings.db_path)
    if site is not None:
        table_id = table_id or site.table_id
        field_map = field_map or site.field_map
        url = url or site.url
        fixture = fixture or site.fixture
    say = (lambda *a: None) if quiet else print

    run_id = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S-%f")[:-3]
    conn = store.connect(db)
    store.start_run(conn, run_id, source)

    counters = {"fetched": 0, "inserted": 0, "updated": 0, "errors": 0, "status": "ok"}
    try:
        if fixture:
            path = Path(fixture)
            if not path.exists():
                candidate = ROOT / fixture
                if candidate.exists():
                    path = candidate
            html = path.read_text(encoding="utf-8")
        else:
            if limiter is not None:
                counters["waited"] = round(limiter.acquire(), 2)
            html = fetch.fetch(url, ua=settings.user_agent, timeout=(site.timeout if site else 8))
        rows = parse.parse_table(html, table_id)
        rows = parse.apply_field_map(rows, field_map or {})
        counters["fetched"] = len(rows)
        for row in rows:
            title = parse.pick(row, parse.TITLE_ALIASES) or next(iter(row.values()), "")
            price = parse.to_price(parse.pick(row, parse.PRICE_ALIASES))
            fp = dedupe.fingerprint(source, title, price)
            outcome = store.upsert_item(conn, fp, source, title, price, run_id)
            counters[outcome] += 1
    except Exception as exc:  # noqa: BLE001 - one bad page must not leave a dangling run
        counters["status"] = "failed"
        counters["error"] = str(exc)
        store.log_error(conn, run_id, str(exc), url)
    finally:
        store.finish_run(conn, run_id, **counters)
        conn.commit()

    changes = _changes_for_run(conn, run_id)
    messages = alert.evaluate({**counters, "run_id": run_id}, policy=policy, changes=changes)
    say(
        f"run {run_id}  fetched={counters['fetched']} inserted={counters['inserted']} "
        f"updated={counters['updated']} errors={counters['errors']} status={counters['status']}"
    )
    if messages:
        alert.emit(messages)
    else:
        say("alerts: none")
    conn.close()
    return {**counters, "run_id": run_id, "alerts": messages, "changes": changes}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Incremental scraper pipeline")
    parser.add_argument("--source", default=None, help="label stored with every row")
    parser.add_argument("--site", default=None, help="site name from config/sites.json")
    parser.add_argument("--config", default=None, help="path to sites.json")
    parser.add_argument("--url")
    parser.add_argument("--fixture")
    parser.add_argument("--table-id", default=None)
    parser.add_argument("--db", default=None)
    parser.add_argument("--webhook", default=None)
    parser.add_argument("--rate", type=float, default=None, help="requests per second for live runs")
    parser.add_argument("--report", action="store_true", help="print a digest and exit")
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args(argv)

    settings = load_settings(args.config)

    if args.report:
        conn = store.connect(args.db or settings.db_path)
        print(report.digest(conn, args.limit))
        conn.close()
        return 0

    site = settings.site(args.site) if args.site else None
    source = args.source or (site.name if site else "demo")
    if not (args.url or args.fixture or site):
        parser.error("pass --site, or --fixture, or --url")

    rate = args.rate or (site.requests_per_second if site else 1.0)
    limiter = politeness.RateLimiter(rate) if (args.url or (site and site.url)) else None

    result = run(
        source,
        url=args.url,
        fixture=args.fixture,
        db=args.db or str(settings.db_path),
        table_id=args.table_id,
        site=site,
        policy=settings.alerts,
        limiter=limiter,
    )
    if args.webhook and result["alerts"]:
        alert.emit(result["alerts"], args.webhook)
    return 1 if result["status"] != "ok" else 0


if __name__ == "__main__":
    sys.exit(main())