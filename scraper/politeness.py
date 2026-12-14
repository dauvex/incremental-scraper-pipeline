"""Politeness: rate limiting and robots.txt.

Both are pure functions plus one injectable clock, so the tests run without
sleeping and without a network. The point is that a scraper which ignores these
gets blocked, and a scraper that hammers a small site deserves to be.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field


class RateLimiter:
    """Token bucket. One token per request, refilled at `rate_per_second`.

    Defaults to a single-slot bucket, which is all a one-page-a-night scrape
    needs. Use `burst` when a run legitimately fetches several pages.
    """

    def __init__(self, rate_per_second: float, burst: int = 1, clock=time.monotonic, sleep=time.sleep):
        if rate_per_second <= 0:
            raise ValueError("rate_per_second must be positive")
        if burst < 1:
            raise ValueError("burst must be at least 1")
        self.rate = rate_per_second
        self.burst = burst
        self._clock = clock
        self._sleep = sleep
        self._tokens = float(burst)
        self._stamp = clock()
        self.waited = 0.0

    def _refill(self) -> None:
        now = self._clock()
        elapsed = now - self._stamp
        if elapsed > 0:
            self._tokens = min(self.burst, self._tokens + elapsed * self.rate)
            self._stamp = now

    def acquire(self) -> float:
        """Block until a token is available. Returns the seconds spent waiting."""
        self._refill()
        if self._tokens >= 1:
            self._tokens -= 1
            return 0.0
        needed = (1 - self._tokens) / self.rate
        self._sleep(needed)
        self.waited += needed
        self._stamp = self._clock()
        self._tokens = 0.0
        return needed

    def try_acquire(self) -> bool:
        """Non-blocking variant, for callers that prefer to skip instead of wait."""
        self._refill()
        if self._tokens < 1:
            return False
        self._tokens -= 1
        return True


@dataclass
class RobotsRules:
    """Parsed subset of robots.txt: allow/disallow prefixes and crawl delay per agent."""

    disallow: dict[str, list[str]] = field(default_factory=dict)
    allow: dict[str, list[str]] = field(default_factory=dict)
    crawl_delay: dict[str, float] = field(default_factory=dict)

    def agents(self) -> list[str]:
        return sorted(set(self.disallow) | set(self.allow) | set(self.crawl_delay))


def parse_robots(text: str) -> RobotsRules:
    """Parse User-agent / Disallow / Allow / Crawl-delay blocks.

    `Allow` is kept as its own list rather than deleting from `disallow`, so
    `allowed()` can apply the usual rule: the longest matching prefix wins.
    """
    rules = RobotsRules()
    agents: list[str] = []
    accepting = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip().lower()
        value = value.strip()

        if key == "user-agent":
            agent = value.lower() or "*"
            if not accepting:
                agents = [agent]
                accepting = True
            else:
                agents.append(agent)
            rules.disallow.setdefault(agent, [])
            rules.allow.setdefault(agent, [])
            continue
        if key in ("disallow", "allow", "crawl-delay"):
            accepting = False
        if not agents:
            continue
        if key == "disallow":
            for agent in agents:
                if value:
                    rules.disallow.setdefault(agent, []).append(value)
        elif key == "allow":
            for agent in agents:
                if value:
                    rules.allow.setdefault(agent, []).append(value)
        elif key == "crawl-delay":
            try:
                delay = float(value)
            except ValueError:
                continue
            for agent in agents:
                rules.crawl_delay[agent] = delay
    return rules


def _agent_key(rules: RobotsRules, user_agent: str) -> str | None:
    """Most specific matching agent, falling back to `*`."""
    ua = user_agent.lower()
    best: str | None = None
    for agent in rules.agents():
        if agent == "*":
            continue
        if agent in ua and (best is None or len(agent) > len(best)):
            best = agent
    if best:
        return best
    return "*" if "*" in rules.agents() else None


def _longest_match(prefixes: list[str], path: str) -> int:
    best = 0
    for prefix in prefixes:
        if prefix == "/" and path.startswith("/"):
            best = max(best, 1)
        elif path.startswith(prefix.rstrip("*")):
            best = max(best, len(prefix.rstrip("*")))
    return best


def allowed(rules: RobotsRules, path: str, user_agent: str = "*") -> bool:
    """Longest matching prefix wins: an `Allow` beats a broader `Disallow`."""
    key = _agent_key(rules, user_agent)
    if key is None:
        return True
    disallowed = _longest_match(rules.disallow.get(key, []), path)
    if disallowed == 0:
        return True
    permitted = _longest_match(rules.allow.get(key, []), path)
    return permitted >= disallowed


def crawl_delay(rules: RobotsRules, user_agent: str = "*") -> float | None:
    key = _agent_key(rules, user_agent)
    if key is None:
        return None
    return rules.crawl_delay.get(key)


def effective_rate(rules: RobotsRules, user_agent: str, requested: float) -> float:
    """Never poll faster than the site asks, even if the config says otherwise."""
    delay = crawl_delay(rules, user_agent)
    if not delay:
        return requested
    return min(requested, 1.0 / delay)