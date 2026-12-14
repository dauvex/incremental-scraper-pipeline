"""Rate limiting and robots.txt handling, with a fake clock so nothing sleeps."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scraper import politeness  # noqa: E402

ROBOTS = """
User-agent: *
Disallow: /private/
Crawl-delay: 2

User-agent: pricebot
Disallow: /
Allow: /public/

Sitemap: https://example.com/sitemap.xml
"""


class FakeClock:
    def __init__(self):
        self.t = 0.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.t += seconds


class RateLimiterTest(unittest.TestCase):
    def test_burst_allows_immediate_requests(self):
        clock = FakeClock()
        limiter = politeness.RateLimiter(1.0, burst=2, clock=clock, sleep=clock.sleep)
        self.assertEqual(limiter.acquire(), 0.0)
        self.assertEqual(limiter.acquire(), 0.0)
        self.assertEqual(clock.sleeps, [])

    def test_waits_for_the_refill(self):
        clock = FakeClock()
        limiter = politeness.RateLimiter(1.0, burst=1, clock=clock, sleep=clock.sleep)
        limiter.acquire()
        waited = limiter.acquire()
        self.assertAlmostEqual(waited, 1.0, places=6)
        self.assertEqual(len(clock.sleeps), 1)
        self.assertAlmostEqual(limiter.waited, 1.0, places=6)

    def test_faster_rate_shortens_the_wait(self):
        clock = FakeClock()
        limiter = politeness.RateLimiter(4.0, burst=1, clock=clock, sleep=clock.sleep)
        limiter.acquire()
        self.assertAlmostEqual(limiter.acquire(), 0.25, places=6)

    def test_try_acquire_does_not_block(self):
        clock = FakeClock()
        limiter = politeness.RateLimiter(1.0, burst=1, clock=clock, sleep=clock.sleep)
        self.assertTrue(limiter.try_acquire())
        self.assertFalse(limiter.try_acquire())
        self.assertEqual(clock.sleeps, [])

    def test_rejects_nonsense_arguments(self):
        with self.assertRaises(ValueError):
            politeness.RateLimiter(0)
        with self.assertRaises(ValueError):
            politeness.RateLimiter(1, burst=0)


class RobotsTest(unittest.TestCase):
    def setUp(self):
        self.rules = politeness.parse_robots(ROBOTS)

    def test_parses_crawl_delay_per_agent(self):
        self.assertEqual(politeness.crawl_delay(self.rules, "Mozilla/5.0"), 2.0)
        self.assertIsNone(politeness.crawl_delay(self.rules, "pricebot"))

    def test_wildcard_disallow_blocks_path(self):
        self.assertFalse(politeness.allowed(self.rules, "/private/x", "Mozilla/5.0"))
        self.assertTrue(politeness.allowed(self.rules, "/prices", "Mozilla/5.0"))

    def test_specific_agent_wins_over_wildcard(self):
        self.assertFalse(politeness.allowed(self.rules, "/anything", "pricebot/1.0"))
        self.assertTrue(politeness.allowed(self.rules, "/public/prices", "pricebot/1.0"))

    def test_unknown_agent_without_wildcard_is_allowed(self):
        rules = politeness.parse_robots("User-agent: other\nDisallow: /\n")
        self.assertTrue(politeness.allowed(rules, "/x", "mybot"))
        self.assertIsNone(politeness.crawl_delay(rules, "mybot"))

    def test_effective_rate_never_exceeds_the_site_delay(self):
        self.assertEqual(politeness.effective_rate(self.rules, "Mozilla/5.0", 10.0), 0.5)
        self.assertEqual(politeness.effective_rate(self.rules, "Mozilla/5.0", 0.2), 0.2)

    def test_comments_and_blank_lines_ignored(self):
        rules = politeness.parse_robots("# nothing here\n\n")
        self.assertEqual(rules.agents(), [])


if __name__ == "__main__":
    unittest.main()