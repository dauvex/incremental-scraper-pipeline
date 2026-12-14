"""Alert rules. Returns plain messages so they can be printed, logged or posted.

Thresholds come from `config/sites.json` (`alerts` block). The defaults match
the demo so `evaluate(run)` keeps working with no arguments.
"""
from __future__ import annotations

import json
import urllib.request

from .config import AlertPolicy

ERROR_RATE_LIMIT = 0.2


def evaluate(run: dict, policy: AlertPolicy | None = None, changes: list[dict] | None = None) -> list[str]:
    """Return one message per broken rule. An empty list means the run is clean."""
    policy = policy or AlertPolicy()
    messages: list[str] = []

    if run.get("status") == "failed":
        messages.append(f"run_failed: {run.get('error', 'unknown error')}")

    fetched = run.get("fetched", 0)
    if fetched == 0:
        messages.append("empty_result: nothing fetched, selector or access may have broken")

    divisor = fetched or 1
    if run.get("errors", 0) / divisor > policy.error_rate_limit:
        messages.append(
            f"high_error_rate: {run['errors']}/{fetched} requests failed "
            f"(limit {policy.error_rate_limit:.0%})"
        )

    if (
        run.get("inserted", 0) == 0
        and run.get("updated", 0) == 0
        and fetched >= policy.no_rows_min_fetched
    ):
        messages.append("no_rows_touched: page parsed but nothing stored, check field mapping")

    for change in changes or []:
        pct = change.get("pct")
        if pct is not None and pct <= -policy.price_drop_pct:
            title = change.get("title", "item")
            messages.append(
                f"price_drop: {title} {change.get('old')} -> {change.get('new')} ({pct:.1f}%)"
            )

    return messages


def emit(messages: list[str], webhook: str | None = None) -> None:
    if not messages:
        return
    text = "\n".join(f"- {m}" for m in messages)
    print("alerts:\n" + text)
    if webhook:
        body = json.dumps({"text": "scraper alert\n" + text}).encode("utf-8")
        req = urllib.request.Request(
            webhook, data=body, headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            urllib.request.urlopen(req, timeout=8).read()
        except Exception as exc:  # noqa: BLE001 - a failed alert must not fail the run
            print(f"webhook failed: {exc}")