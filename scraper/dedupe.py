"""Content fingerprinting: same row twice must not create a second record."""
from __future__ import annotations

import hashlib
import re

_WS = re.compile(r"\s+")


def normalise(value: object) -> str:
    if value is None:
        return ""
    return _WS.sub(" ", str(value)).strip().lower()


def fingerprint(source: str, title: str, price: float | None) -> str:
    price_part = "" if price is None else f"{price:.2f}"
    basis = "|".join((normalise(source), normalise(title), price_part))
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:32]
