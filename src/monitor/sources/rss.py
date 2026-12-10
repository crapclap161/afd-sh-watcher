from __future__ import annotations

import calendar
from datetime import datetime, timezone

import feedparser
from bs4 import BeautifulSoup

from ..util import norm_ws
from .base import RawItem


def parse_feed(content: bytes) -> list[RawItem]:
    feed = feedparser.parse(content)
    if feed.bozo and not feed.entries:
        raise ValueError("feed not parseable")
    items = []
    for e in feed.entries:
        link = e.get("link")
        if not link:
            continue
        summary = BeautifulSoup(e.get("summary", "") or "", "html.parser").get_text(" ")
        t = e.get("published_parsed") or e.get("updated_parsed")
        date = datetime.fromtimestamp(calendar.timegm(t), timezone.utc).strftime("%Y-%m-%d") if t else None
        items.append(RawItem(url=link, title=norm_ws(e.get("title", "")), text=norm_ws(summary), published_date=date))
    return items
