"""Render runs and price changes as Markdown or CSV.

Same idea as the ETL repo: the output is meant to be pasted into a status note,
so it stays a table and a couple of lines. No templating, no HTML.
"""
from __future__ import annotations

import csv
import io

from . import history


def _arrow(old, new) -> str:
    if old is None:
        return f"{new}"
    return f"{old} -> {new}"


def run_markdown(run: dict, alerts: list[str] | None = None, errors: list[dict] | None = None) -> str:
    lines = [
        f"### Run `{run.get('run_id')}`",
        "",
        f"- source: `{run.get('source')}`",
        f"- status: **{run.get('status')}**",
        f"- fetched / inserted / updated: {run.get('fetched', 0)} / "
        f"{run.get('inserted', 0)} / {run.get('updated', 0)}",
        f"- errors: {run.get('errors', 0)}",
    ]
    if alerts:
        lines.extend(["", "Alerts:"] + [f"- {message}" for message in alerts])
    else:
        lines.extend(["", "Alerts: none"])
    if errors:
        lines.extend(["", "| URL | Message |", "|---|---|"])
        for row in errors:
            lines.append(f"| {row.get('url') or '-'} | {row.get('message', '')} |")
    return "\n".join(lines)


def changes_markdown(changes: list[dict], limit: int = 10) -> str:
    if not changes:
        return "No price changes recorded."
    lines = ["| Item | Change | % | Seen |", "|---|---|---|---|"]
    for change in changes[:limit]:
        lines.append(
            f"| {change['title']} | {_arrow(change['old'], change['new'])} | "
            f"{change['pct']:+.2f}% | {change['observed_at']} |"
        )
    return "\n".join(lines)


def items_csv(rows: list[dict]) -> str:
    buffer = io.StringIO()
    if not rows:
        return ""
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def digest(conn, limit: int = 5) -> str:
    """Everything a nightly message needs, from one database handle."""
    counts = history.counts(conn)
    runs = history.recent_runs(conn, limit)
    lines = [
        "## Scraper digest",
        "",
        f"- items tracked: {counts['items']}",
        f"- runs recorded: {counts['runs']}",
        f"- price changes: {counts['price_changes']}",
        f"- logged errors: {counts['errors']}",
        "",
        "| Run | Source | Fetched | Inserted | Updated | Errors | Status |",
        "|---|---|---|---|---|---|---|",
    ]
    for run in runs:
        lines.append(
            f"| `{run['run_id']}` | {run['source']} | {run['fetched']} | {run['inserted']} | "
            f"{run['updated']} | {run['errors']} | {run['status']} |"
        )
    lines.extend(["", changes_markdown(history.price_changes(conn, limit))])
    return "\n".join(lines)