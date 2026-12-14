"""Site configuration parsing and validation."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scraper.config import AlertPolicy, ConfigError, SiteConfig, load_settings  # noqa: E402


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name).resolve()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, payload) -> Path:
        path = self.dir / "sites.json"
        path.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding="utf-8")
        return path

    def test_repo_config_has_demo_and_supplier(self):
        settings = load_settings()
        self.assertIn("demo", settings.sites)
        self.assertEqual(settings.sites["demo"].table_id, "prices")
        self.assertEqual(settings.sites["supplier"].requests_per_second, 0.5)
        self.assertEqual(settings.alerts.price_drop_pct, 15.0)

    def test_missing_file_yields_empty_sites(self):
        settings = load_settings(path=self.dir / "none.json", root=self.dir)
        self.assertEqual(settings.sites, {})
        self.assertEqual(settings.db_path, self.dir / "build" / "scraper.db")

    def test_unknown_site_raises_with_hint(self):
        settings = load_settings()
        with self.assertRaises(ConfigError) as ctx:
            settings.site("nope")
        self.assertIn("demo", str(ctx.exception))

    def test_site_needs_a_target(self):
        with self.assertRaises(ConfigError):
            SiteConfig(name="x")

    def test_site_rejects_duplicate_names(self):
        path = self.write({"sites": [{"name": "a", "fixture": "f.html"},
                                     {"name": "a", "fixture": "g.html"}]})
        with self.assertRaises(ConfigError):
            load_settings(path=path, root=self.dir)

    def test_unknown_top_level_key_rejected(self):
        path = self.write({"db": "x.db", "proxies": []})
        with self.assertRaises(ConfigError):
            load_settings(path=path, root=self.dir)

    def test_broken_json_rejected(self):
        path = self.write("[ not an object")
        with self.assertRaises(ConfigError):
            load_settings(path=path, root=self.dir)

    def test_field_map_is_copied_not_shared(self):
        path = self.write({"sites": [{"name": "a", "fixture": "f.html",
                                      "field_map": {"title": "product"}}]})
        settings = load_settings(path=path, root=self.dir)
        self.assertEqual(settings.sites["a"].field_map, {"title": "product"})

    def test_alert_policy_bounds(self):
        with self.assertRaises(ConfigError):
            AlertPolicy(error_rate_limit=1.5)
        with self.assertRaises(ConfigError):
            AlertPolicy(price_drop_pct=0)

    def test_rate_must_be_positive(self):
        with self.assertRaises(ConfigError):
            SiteConfig(name="x", fixture="f.html", requests_per_second=0)


if __name__ == "__main__":
    unittest.main()