"""Read-side history: runs, price movements, snapshots."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scraper import history, store  # noqa: E402


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = store.connect(Path(self.tmp.name) / "h.db")
        store.start_run(self.conn, "run-1", "demo")
        store.upsert_item(self.conn, "fp-a", "demo", "Steel Bottle", 20.0, "run-1")
        store.finish_run(self.conn, "run-1", fetched=1, inserted=1, status="ok")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_first_insert_records_a_history_row_without_old_price(self):
        rows = self.conn.execute("SELECT old_price, new_price FROM price_history").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0][0])
        self.assertEqual(rows[0][1], 20.0)

    def test_price_change_is_recorded_once(self):
        store.start_run(self.conn, "run-2", "demo")
        store.upsert_item(self.conn, "fp-a", "demo", "Steel Bottle", 20.0, "run-2")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM price_history").fetchone()[0], 1)

        store.upsert_item(self.conn, "fp-a", "demo", "Steel Bottle", 15.0, "run-2")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM price_history").fetchone()[0], 2)

    def test_price_changes_compute_percentage(self):
        store.start_run(self.conn, "run-2", "demo")
        store.upsert_item(self.conn, "fp-a", "demo", "Steel Bottle", 10.0, "run-2")
        changes = history.price_changes(self.conn)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["title"], "Steel Bottle")
        self.assertAlmostEqual(changes[0]["pct"], -50.0, places=2)

    def test_recent_runs_returns_newest_first(self):
        store.start_run(self.conn, "run-2", "demo")
        store.finish_run(self.conn, "run-2", fetched=2, inserted=0, updated=1, status="ok")
        runs = history.recent_runs(self.conn, 5)
        self.assertEqual({r["run_id"] for r in runs}, {"run-1", "run-2"})
        self.assertEqual(runs[0]["run_id"], "run-2")

    def test_run_detail_includes_errors(self):
        store.start_run(self.conn, "run-3", "demo")
        store.log_error(self.conn, "run-3", "timeout", "https://example.com")
        store.finish_run(self.conn, "run-3", status="failed")
        detail = history.run_detail(self.conn, "run-3")
        self.assertEqual(detail["run"]["status"], "failed")
        self.assertEqual(detail["errors"][0]["message"], "timeout")

    def test_run_detail_missing_run(self):
        self.assertIsNone(history.run_detail(self.conn, "nope"))

    def test_snapshot_and_counts(self):
        rows = history.item_snapshot(self.conn)
        self.assertEqual(rows[0]["title"], "Steel Bottle")
        counts = history.counts(self.conn)
        self.assertEqual(counts["items"], 1)
        self.assertEqual(counts["runs"], 1)
        self.assertEqual(counts["price_changes"], 1)


if __name__ == "__main__":
    unittest.main()