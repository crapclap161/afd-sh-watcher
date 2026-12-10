from __future__ import annotations

from . import landtag_pm
from .base import RawItem
from .rss import parse_feed


def collect(fetcher, cfg, known_urls: set[str], limit: int = 15) -> list[RawItem]:
    if cfg.adapter == "rss":
        r = fetcher.get(cfg.endpoint, cfg.allowed_hosts)
        return parse_feed(r.content)
    if cfg.adapter == "landtag_pm":
        return landtag_pm.collect(fetcher, cfg, known_urls, limit)
    raise ValueError(f"unbekannter Adapter {cfg.adapter}")
