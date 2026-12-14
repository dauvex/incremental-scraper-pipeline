"""HTML table extraction using html.parser (no dependency, no regex on HTML).

Selector strategy: the first <table> whose id matches `table_id`, else the first
<table> on the page. Header row supplies keys; each body row becomes one dict.
A config can then rename those keys (`field_map`) without touching the parser.
"""
from __future__ import annotations

import re
from html.parser import HTMLParser

_WS = re.compile(r"\s+")
_CURRENCY = "$€£¥₹ "

#: Header names that usually mean "the thing" and "what it costs".
TITLE_ALIASES = ("name", "title", "product", "item")
PRICE_ALIASES = ("price", "unit_price", "cost", "amount")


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


def normalise_header(name: str) -> str:
    return _WS.sub("_", name.strip().lower())


def parse_table(html: str, table_id: str | None = None) -> list[dict]:
    """Rows as dicts keyed by lower-cased headers. Short rows are dropped."""
    parser = _TableParser(table_id)
    parser.feed(html)
    if not parser.rows:
        return []
    header = [normalise_header(h) for h in parser.rows[0]]
    records = []
    for row in parser.rows[1:]:
        if len(row) != len(header):
            continue
        records.append(dict(zip(header, row)))
    return records


def apply_field_map(records: list[dict], mapping: dict[str, str]) -> list[dict]:
    """Rename columns: `{"title": "product", "price": "unit_price"}`.

    Columns not mentioned are kept under their original name, so a partial map
    still yields inspectable rows while the run is being set up.
    """
    if not mapping:
        return records
    renamed = []
    for record in records:
        out = {key: value for key, value in record.items() if key not in mapping.values()}
        for target, source in mapping.items():
            if source in record:
                out[target] = record[source]
        renamed.append(out)
    return renamed


def pick(record: dict, candidates: tuple[str, ...]) -> str | None:
    for key in candidates:
        value = record.get(key)
        if value not in (None, ""):
            return value
    return None


def to_price(value: str | None) -> float | None:
    """Parse '$1,299.00', '1.299,00 EUR' and 'n/a'.

    A lone comma followed by exactly two digits is read as a decimal separator;
    anything else is treated as a thousands separator.
    """
    if value is None:
        return None
    text = "".join(ch for ch in str(value) if ch not in _CURRENCY and ch.isprintable()).strip()
    text = text.replace(" ", "")
    if not text:
        return None
    if "," in text and "." in text:
        # Whichever separator comes last is the decimal one.
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        head, _, tail = text.rpartition(",")
        if len(tail) == 2 and head.replace(",", "").isdigit():
            text = f"{head}.{tail}"
        else:
            text = text.replace(",", "")
    cleaned = "".join(ch for ch in text if ch.isdigit() or ch in ".-")
    if not cleaned or cleaned in {"-", "."}:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None