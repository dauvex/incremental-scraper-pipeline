"""Alert rules. Returns plain messages so they can be printed, logged or posted."""
from __future__ import annotations

import json
import urllib.request

ERROR_RATE_LIMIT = 0.2


def evaluate(run: dict) -> list[str]:
    messages: list[str] = []
    if run.get("status") == "failed":
        messages.append(f"run_failed: {run.get('error', 'unknown error')}")
    if run.get("fetched", 0) == 0:
        messages.append("empty_result: nothing fetched — selector or access may have broken")
    fetched = run.get("fetched", 0) or 1
    if run.get("errors", 0) / fetched > ERROR_RATE_LIMIT:
        messages.append(f"high_error_rate: {run['errors']}/{fetched} requests failed")
    if run.get("inserted", 0) == 0 and run.get("updated", 0) == 0 and fetched > 1:
        messages.append("no_rows_touched: page parsed but nothing stored — check field mapping")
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
        except Exception as exc:  # noqa: BLE001
            print(f"webhook failed: {exc}")
