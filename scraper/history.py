"""Read-side queries: recent runs, price changes, item snapshots.

Kept out of `store.py` so the write path stays small and the reporting code can
be changed without touching the schema.
"""
from __future__ import annotations

import sqlite3

RUN_COLUMNS = (
    "run_id",
    "source",
    "started_at",
    "fetched",
    "inserted",
    "updated",
    "errors",
    "status",
)


def recent_runs(conn: sqlite3.Connection, limit: int = 10) -> list[dict]:
    rows = conn.execute(
        "SELECT run_id, source, started_at, fetched, inserted, updated, errors, status "
        "FROM runs ORDER BY started_at DESC, rowid DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [dict(zip(RUN_COLUMNS, row)) for row in rows]


def price_changes(conn: sqlite3.Connection, limit: int = 20) -> list[dict]:
    """Most recent price movements with the percentage each represents."""
    rows = conn.execute(
        "SELECT i.title, h.old_price, h.new_price, h.observed_at, h.run_id "
        "FROM price_history h JOIN items i ON i.id = h.item_id "
        "WHERE h.old_price IS NOT NULL AND h.old_price > 0 "
        "ORDER BY h.id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    out = []
    for title, old, new, observed_at, run_id in rows:
        pct = (new - old) / old * 100.0
        out.append(
            {
                "title": title,
                "old": old,
                "new": new,
                "pct": round(pct, 2),
                "observed_at": observed_at,
                "run_id": run_id,
            }
        )
    return out


def item_snapshot(conn: sqlite3.Connection, limit: int = 50) -> list[dict]:
    rows = conn.execute(
        "SELECT source, title, price, first_seen, last_seen FROM items "
        "ORDER BY last_seen DESC LIMIT ?",
        (limit,),
    ).fetchall()
    keys = ("source", "title", "price", "first_seen", "last_seen")
    return [dict(zip(keys, row)) for row in rows]


def run_detail(conn: sqlite3.Connection, run_id: str) -> dict | None:
    run = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    if run is None:
        return None
    errors = conn.execute(
        "SELECT url, message, at FROM errors WHERE run_id = ? ORDER BY id", (run_id,)
    ).fetchall()
    return {"run": dict(run), "errors": [dict(zip(("url", "message", "at"), row)) for row in errors]}


def counts(conn: sqlite3.Connection) -> dict:
    return {
        "items": conn.execute("SELECT COUNT(*) FROM items").fetchone()[0],
        "runs": conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0],
        "price_changes": conn.execute("SELECT COUNT(*) FROM price_history").fetchone()[0],
        "errors": conn.execute("SELECT COUNT(*) FROM errors").fetchone()[0],
    }