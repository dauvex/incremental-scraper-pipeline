"""SQLite state store: items, runs, errors, price history."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DDL = """
CREATE TABLE IF NOT EXISTS items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint TEXT UNIQUE NOT NULL,
    source      TEXT NOT NULL,
    title       TEXT NOT NULL,
    price       REAL,
    first_seen  TEXT NOT NULL,
    last_seen   TEXT NOT NULL,
    last_run    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    run_id     TEXT PRIMARY KEY,
    source     TEXT,
    started_at TEXT,
    finished_at TEXT,
    fetched    INTEGER DEFAULT 0,
    inserted   INTEGER DEFAULT 0,
    updated    INTEGER DEFAULT 0,
    errors     INTEGER DEFAULT 0,
    status     TEXT
);
CREATE TABLE IF NOT EXISTS errors (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id  TEXT NOT NULL,
    url     TEXT,
    message TEXT,
    at      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS price_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id     INTEGER NOT NULL,
    old_price   REAL,
    new_price   REAL NOT NULL,
    observed_at TEXT NOT NULL,
    run_id      TEXT NOT NULL
);
"""


def connect(path: str | Path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(DDL)
    conn.commit()
    return conn


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _record_price_change(conn, item_id: int, old: float | None, new: float | None, run_id: str) -> None:
    if new is None:
        return
    if old is not None and abs(old - new) < 1e-9:
        return
    conn.execute(
        "INSERT INTO price_history (item_id, old_price, new_price, observed_at, run_id)"
        " VALUES (?,?,?,?,?)",
        (item_id, old, new, now(), run_id),
    )


def upsert_item(conn, fingerprint_value: str, source: str, title: str, price: float | None,
                run_id: str) -> str:
    """Return 'inserted' or 'updated'. A changed price lands in price_history."""
    stamp = now()
    row = conn.execute(
        "SELECT id, price FROM items WHERE fingerprint = ?", (fingerprint_value,)
    ).fetchone()
    if row is None:
        cur = conn.execute(
            "INSERT INTO items (fingerprint, source, title, price, first_seen, last_seen, last_run)"
            " VALUES (?,?,?,?,?,?,?)",
            (fingerprint_value, source, title, price, stamp, stamp, run_id),
        )
        _record_price_change(conn, int(cur.lastrowid), None, price, run_id)
        return "inserted"
    _record_price_change(conn, int(row["id"]), row["price"], price, run_id)
    conn.execute(
        "UPDATE items SET last_seen = ?, last_run = ?, price = COALESCE(?, price) WHERE id = ?",
        (stamp, run_id, price, row["id"]),
    )
    return "updated"


def start_run(conn, run_id: str, source: str) -> None:
    conn.execute(
        "INSERT INTO runs (run_id, source, started_at, status) VALUES (?,?,?,?)",
        (run_id, source, now(), "running"),
    )
    conn.commit()


def finish_run(conn, run_id: str, **counters) -> None:
    conn.execute(
        "UPDATE runs SET finished_at=?, fetched=?, inserted=?, updated=?, errors=?, status=?"
        " WHERE run_id=?",
        (
            now(),
            counters.get("fetched", 0),
            counters.get("inserted", 0),
            counters.get("updated", 0),
            counters.get("errors", 0),
            counters.get("status", "ok"),
            run_id,
        ),
    )
    conn.commit()


def log_error(conn, run_id: str, message: str, url: str | None = None) -> None:
    conn.execute("INSERT INTO errors (run_id, url, message, at) VALUES (?,?,?,?)",
                 (run_id, url, message, now()))
    conn.commit()


def count_items(conn) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM items").fetchone()[0])