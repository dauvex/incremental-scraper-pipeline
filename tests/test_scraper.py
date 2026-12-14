from __future__ import annotations

import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scraper import alert, cli, dedupe, fetch, parse   # noqa: E402

FIXTURE = ROOT / "fixtures" / "sample.html"


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _opener_failing(times):
    state = {"n": 0}

    def opener(request, timeout=None):
        state["n"] += 1
        if state["n"] <= times:
            raise fetch.urllib.error.HTTPError(request.full_url, 503, "busy", None, None)
        return _FakeResponse(b"<html><table><tr><th>name</th></tr><tr><td>x</td></tr></table></html>")

    return opener


class ParseTest(unittest.TestCase):
    def test_parses_fixture_rows(self):
        rows = parse.parse_table(FIXTURE.read_text(encoding="utf-8"), "prices")
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["name"], "Steel Bottle 750 ml")

    def test_price_cleaning(self):
        self.assertEqual(parse.to_price("$1,299.00"), 1299.00)
        self.assertIsNone(parse.to_price("n/a"))


class DedupeTest(unittest.TestCase):
    def test_normalisation_makes_fingerprint_stable(self):
        a = dedupe.fingerprint("src", "Steel  Bottle", 18.9)
        b = dedupe.fingerprint("SRC", " steel bottle ", 18.90)
        self.assertEqual(a, b)


class FetchTest(unittest.TestCase):
    def test_retries_then_succeeds(self):
        sleeps = []
        text = fetch.fetch("https://example.com", opener=_opener_failing(2),
                           sleep=sleeps.append, backoff=0.01)
        self.assertIn("<table>", text)
        self.assertEqual(len(sleeps), 2)

    def test_gives_up_after_retries(self):
        with self.assertRaises(fetch.FetchError):
            fetch.fetch("https://example.com", opener=_opener_failing(5),
                        retries=3, sleep=lambda _: None, backoff=0.01)


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "s.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_first_run_inserts_then_second_is_idempotent(self):
        first = cli.run("demo", url=None, fixture=str(FIXTURE), db=self.db, table_id="prices")
        self.assertEqual(first["inserted"], 5)
        self.assertEqual(first["alerts"], [])
        second = cli.run("demo", url=None, fixture=str(FIXTURE), db=self.db, table_id="prices")
        self.assertEqual(second["inserted"], 0)
        self.assertEqual(second["updated"], 5)

    def test_alert_when_empty(self):
        messages = alert.evaluate({"fetched": 0, "inserted": 0, "updated": 0, "errors": 0})
        self.assertTrue(any(m.startswith("empty_result") for m in messages))

    def test_alert_on_high_error_rate(self):
        messages = alert.evaluate({"fetched": 10, "inserted": 2, "updated": 0, "errors": 5})
        self.assertTrue(any(m.startswith("high_error_rate") for m in messages))


if __name__ == "__main__":
    unittest.main()
