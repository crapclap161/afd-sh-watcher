"""Landtag Sachsen-Anhalt: Pressemitteilungen (HTML-Liste -> PDF). Live verifiziert am 2026-12-10."""
from __future__ import annotations

import io
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from pypdf import PdfReader

from ..util import norm_ws
from .base import RawItem

MAX_PDF_BYTES = 15_000_000
MAX_PDF_PAGES = 100
LINE = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4})\s*[-‒–]\s*(.+?)\s*\(PDF;[^)]*\)\s*$")


def parse_list(html: str, base_url: str) -> list[RawItem]:
    soup = BeautifulSoup(html, "html.parser")
    main = soup.find("main") or soup
    out = []
    for a in main.find_all("a", href=True):
        href = a["href"]
        if "/fileadmin/Downloads/Pressemitteilungen_" not in href:
            continue
        label = norm_ws(a.get_text(" "))
        m = LINE.match(label)
        date = f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None
        title = m.group(4) if m else label
        out.append(RawItem(url=urljoin(base_url, href), title=title, text="", published_date=date))
    return out


def pdf_text(content: bytes) -> str:
    r = PdfReader(io.BytesIO(content))
    if len(r.pages) > MAX_PDF_PAGES:
        raise ValueError("pdf too long")
    return norm_ws(" ".join((p.extract_text() or "") for p in r.pages))


def collect(fetcher, cfg, known_urls: set[str], limit: int = 15) -> list[RawItem]:
    base = cfg.endpoint
    listing = parse_list(fetcher.get(base, cfg.allowed_hosts).text, base)
    items = []
    for it in listing:
        if it.url in known_urls:
            continue
        if len(items) >= limit:
            break
        try:
            r = fetcher.get(it.url, cfg.allowed_hosts, max_bytes=MAX_PDF_BYTES)
            it.text = pdf_text(r.content)
        except Exception:  # einzelnes PDF defekt: überspringen, Quelle bleibt ok/partial
            continue
        if not it.text:
            continue  # Scan ohne Text: kein erratenes Ergebnis
        items.append(it)
    return items
