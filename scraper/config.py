"""Site configuration.

`config/sites.json` describes each target once, so the CLI stops carrying a
growing set of flags and a new site is a config edit rather than a code change.

    from scraper.config import load_settings
    settings = load_settings()
    site = settings.site("demo")
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_CONFIG = Path("config") / "sites.json"


class ConfigError(ValueError):
    """Raised for a settings file that cannot be used as written."""


@dataclass(frozen=True)
class SiteConfig:
    name: str
    url: str | None = None
    fixture: str | None = None
    table_id: str | None = None
    field_map: dict[str, str] = field(default_factory=dict)
    requests_per_second: float = 1.0
    timeout: int = 8

    def __post_init__(self) -> None:
        if not self.url and not self.fixture:
            raise ConfigError(f"site {self.name!r} needs either url or fixture")
        if self.requests_per_second <= 0:
            raise ConfigError(f"site {self.name!r}: requests_per_second must be positive")


@dataclass(frozen=True)
class AlertPolicy:
    error_rate_limit: float = 0.2
    price_drop_pct: float = 15.0
    no_rows_min_fetched: int = 2

    def __post_init__(self) -> None:
        if not 0 <= self.error_rate_limit <= 1:
            raise ConfigError("alerts.error_rate_limit must be between 0 and 1")
        if self.price_drop_pct <= 0:
            raise ConfigError("alerts.price_drop_pct must be positive")


@dataclass(frozen=True)
class Settings:
    root: Path
    db_path: Path
    sites: dict[str, SiteConfig] = field(default_factory=dict)
    alerts: AlertPolicy = field(default_factory=AlertPolicy)
    user_agent: str = "data-pipeline-demo/1.0 (+https://github.com/dauvex)"

    def site(self, name: str) -> SiteConfig:
        try:
            return self.sites[name]
        except KeyError:
            known = ", ".join(sorted(self.sites)) or "none"
            raise ConfigError(f"unknown site {name!r}; configured: {known}") from None


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _site_from_dict(raw: dict) -> SiteConfig:
    if "name" not in raw:
        raise ConfigError("each site needs a name")
    return SiteConfig(
        name=raw["name"],
        url=raw.get("url"),
        fixture=raw.get("fixture"),
        table_id=raw.get("table_id"),
        field_map=dict(raw.get("field_map") or {}),
        requests_per_second=float(raw.get("requests_per_second", 1.0)),
        timeout=int(raw.get("timeout", 8)),
    )


def load_settings(path: str | Path | None = None, root: str | Path | None = None) -> Settings:
    root_path = Path(root).resolve() if root else _repo_root()
    cfg_path = Path(path) if path else root_path / DEFAULT_CONFIG

    raw: dict = {}
    if cfg_path.exists():
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ConfigError(f"{cfg_path}: not valid JSON ({exc})") from exc
        if not isinstance(raw, dict):
            raise ConfigError(f"{cfg_path}: top level must be an object")

    unknown = set(raw) - {"db", "sites", "alerts", "user_agent"}
    if unknown:
        raise ConfigError(f"unknown config keys: {', '.join(sorted(unknown))}")

    sites: dict[str, SiteConfig] = {}
    for item in raw.get("sites") or []:
        site = _site_from_dict(item)
        if site.name in sites:
            raise ConfigError(f"duplicate site name {site.name!r}")
        sites[site.name] = site

    alerts_raw = raw.get("alerts") or {}
    alerts = AlertPolicy(
        error_rate_limit=float(alerts_raw.get("error_rate_limit", AlertPolicy.error_rate_limit)),
        price_drop_pct=float(alerts_raw.get("price_drop_pct", AlertPolicy.price_drop_pct)),
        no_rows_min_fetched=int(
            alerts_raw.get("no_rows_min_fetched", AlertPolicy.no_rows_min_fetched)
        ),
    )

    return Settings(
        root=root_path,
        db_path=root_path / raw.get("db", "build/scraper.db"),
        sites=sites,
        alerts=alerts,
        user_agent=raw.get("user_agent", Settings.user_agent),
    )