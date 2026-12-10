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


def article_text(fetcher, cfg, url: str, max_chars: int = 12_000) -> str:
    """Artikeltext einer Redaktionsseite (nur Absätze im Artikelbereich). Wird nie veröffentlicht."""
    from bs4 import BeautifulSoup

    from ..util import norm_ws
    r = fetcher.get(url, cfg.allowed_hosts)
    soup = BeautifulSoup(r.text, "html.parser")
    for t in soup(["script", "style", "nav", "header", "footer", "aside", "form"]):
        t.decompose()
    root = soup.find("article") or soup.find("main") or soup
    paras = [norm_ws(p.get_text(" ")) for p in root.find_all(["p", "h2", "h3", "li"])]
    return norm_ws(" ".join(x for x in paras if len(x) > 25))[:max_chars]


def fetch_text(fetcher, cfg, url: str) -> str:
    """Text eines bereits bekannten Dokuments erneut abrufen (für Warteschlangen-Einträge, die nicht mehr im Feed/in der Liste stehen)."""
    if cfg.adapter == "landtag_pm":
        r = fetcher.get(url, cfg.allowed_hosts, max_bytes=landtag_pm.MAX_PDF_BYTES)
        return landtag_pm.pdf_text(r.content)
    return article_text(fetcher, cfg, url)
