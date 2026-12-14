"""HTML table extraction using html.parser (no dependency, no regex on HTML).

Selector strategy: the first <table> whose id matches `table_id`, else the first
<table> on the page. Header row supplies keys; each body row becomes one dict.
"""
from __future__ import annotations

from html.parser import HTMLParser


class _TableParser(HTMLParser):
    def __init__(self, table_id: str | None = None):
        super().__init__(convert_charrefs=True)
        self.table_id = table_id
        self.depth = 0
        self.in_target = False
        self.done = False
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "table":
            self.depth += 1
            if not self.done and (self.table_id is None or attrs.get("id") == self.table_id):
                self.in_target = True
        elif self.in_target and tag == "tr":
            self._row = []
        elif self.in_target and tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if self.in_target and tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif self.in_target and tag == "tr" and self._row is not None:
            if any(cell for cell in self._row):
                self.rows.append(self._row)
            self._row = None
        elif tag == "table" and self.in_target:
            self.in_target = False
            self.done = True

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def parse_table(html: str, table_id: str | None = None) -> list[dict]:
    parser = _TableParser(table_id)
    parser.feed(html)
    if not parser.rows:
        return []
    header = [h.lower().replace(" ", "_") for h in parser.rows[0]]
    records = []
    for row in parser.rows[1:]:
        if len(row) != len(header):
            continue
        records.append(dict(zip(header, row)))
    return records


def to_price(value: str) -> float | None:
    cleaned = "".join(ch for ch in value if ch.isdigit() or ch == ".")
    try:
        return float(cleaned) if cleaned else None
    except ValueError:
        return None
