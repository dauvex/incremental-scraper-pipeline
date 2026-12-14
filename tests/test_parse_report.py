"""Field mapping, price parsing edge cases, alert policy and report rendering."""
from __future__ import annotations

import sys
import hashlib
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scraper import alert, parse, report, store  # noqa: E402
from scraper.config import AlertPolicy          # noqa: E402

FIXTURE = ROOT / "fixtures" / "sample.html"


class ParseExtensionTest(unittest.TestCase):
    def test_field_map_renames_and_keeps_extras(self):
        rows = [{"product": "Mug", "unit_price": "$9.50", "sku": "X1"}]
        mapped = parse.apply_field_map(rows, {"title": "product", "price": "unit_price"})
        self.assertEqual(mapped, [{"sku": "X1", "title": "Mug", "price": "$9.50"}])

    def test_empty_field_map_is_a_passthrough(self):
        rows = [{"name": "Mug"}]
        self.assertIs(parse.apply_field_map(rows, {}), rows)

    def test_pick_prefers_alias_order(self):
        row = {"name": "Mug", "title": "Cup"}
        self.assertEqual(parse.pick(row, parse.TITLE_ALIASES), "Mug")
        self.assertIsNone(parse.pick({}, parse.TITLE_ALIASES))

    def test_price_variants(self):
        self.assertEqual(parse.to_price("$1,299.00"), 1299.0)
        self.assertEqual(parse.to_price("€12,50"), 12.50)
        self.assertEqual(parse.to_price("1.299,00 EUR"), 1299.0)
        self.assertIsNone(parse.to_price("n/a"))
        self.assertIsNone(parse.to_price(""))
        self.assertIsNone(parse.to_price(None))

    def test_header_normalisation(self):
        html = "<table><tr><th>Unit Price</th></tr><tr><td>5</td></tr></table>"
        rows = parse.parse_table(html)
        self.assertEqual(list(rows[0]), ["unit_price"])

    def test_unknown_table_id_yields_nothing(self):
        self.assertEqual(parse.parse_table(FIXTURE.read_text(encoding="utf-8"), "missing"), [])


class AlertPolicyTest(unittest.TestCase):
    def clean_run(self, **overrides):
        base = {"fetched": 5, "inserted": 3, "updated": 2, "errors": 0, "status": "ok"}
        base.update(overrides)
        return base

    def test_clean_run_has_no_alerts(self):
        self.assertEqual(alert.evaluate(self.clean_run()), [])

    def test_strict_error_rate_catches_small_rates(self):
        run = self.clean_run(errors=1, fetched=10)
        self.assertEqual(alert.evaluate(run), [])
        strict = AlertPolicy(error_rate_limit=0.05)
        self.assertTrue(any(m.startswith("high_error_rate") for m in alert.evaluate(run, strict)))

    def test_no_rows_touched_respects_min_fetched(self):
        run = self.clean_run(inserted=0, updated=0, fetched=1)
        self.assertEqual(alert.evaluate(run), [])
        run["fetched"] = 3
        self.assertTrue(any(m.startswith("no_rows_touched") for m in alert.evaluate(run)))

    def test_failed_run_reports_error(self):
        messages = alert.evaluate(self.clean_run(status="failed", error="boom"))
        self.assertTrue(any("run_failed" in m and "boom" in m for m in messages))

    def test_price_drop_above_threshold(self):
        changes = [{"title": "Steel Bottle", "old": 20.0, "new": 10.0, "pct": -50.0}]
        messages = alert.evaluate(self.clean_run(), changes=changes)
        self.assertTrue(any(m.startswith("price_drop") for m in messages))

    def test_small_price_move_is_silent(self):
        changes = [{"title": "Mug", "old": 10.0, "new": 9.5, "pct": -5.0}]
        self.assertEqual(alert.evaluate(self.clean_run(), changes=changes), [])


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = store.connect(Path(self.tmp.name) / "r.db")
        store.start_run(self.conn, "run-9", "demo")
        store.upsert_item(self.conn, "fp", "demo", "Mug", 10.0, "run-9")
        store.finish_run(self.conn, "run-9", fetched=1, inserted=1, status="ok")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_run_markdown_lists_alerts_and_errors(self):
        text = report.run_markdown(
            {"run_id": "run-9", "source": "demo", "status": "failed", "fetched": 1,
             "inserted": 0, "updated": 0, "errors": 1},
            alerts=["empty_result: nothing fetched"],
            errors=[{"url": "https://example.com", "message": "timeout"}],
        )
        self.assertIn("empty_result", text)
        self.assertIn("timeout", text)
        self.assertIn("**failed**", text)

    def test_changes_markdown_handles_empty(self):
        self.assertEqual(report.changes_markdown([]), "No price changes recorded.")

    def test_items_csv_has_header_and_row(self):
        text = report.items_csv([{"a": 1, "b": 2}])
        self.assertEqual(text.strip().splitlines(), ["a,b", "1,2"])

    def test_digest_contains_counts_and_tables(self):
        text = report.digest(self.conn, 3)
        self.assertIn("items tracked: 1", text)
        self.assertIn("| Run |", text)
        self.assertIn("run-9", text)


if __name__ == "__main__":
    unittest.main()