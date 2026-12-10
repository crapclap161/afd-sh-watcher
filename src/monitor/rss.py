"""RSS 2.0 über xml.etree (kein String-XML)."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import format_datetime


def _rfc822(day_or_ts: str | None, fallback: str) -> str:
    s = day_or_ts or fallback
    dt = datetime.fromisoformat(s.replace("Z", "+00:00")) if "T" in s else datetime.fromisoformat(s + "T00:00:00+00:00")
    return format_datetime(dt.astimezone(timezone.utc))


def build_feed(title: str, link: str, description: str, items: list[dict], self_url: str) -> bytes:
    """items: guid, title, link, description, date(ISO), sources[{url,name}]"""
    rss = ET.Element("rss", {"version": "2.0", "xmlns:atom": "http://www.w3.org/2005/Atom"})
    ch = ET.SubElement(rss, "channel")
    ET.SubElement(ch, "title").text = title
    ET.SubElement(ch, "link").text = link
    ET.SubElement(ch, "description").text = description
    ET.SubElement(ch, "language").text = "de-DE"
    ET.SubElement(ch, "{http://www.w3.org/2005/Atom}link", {"href": self_url, "rel": "self", "type": "application/rss+xml"})
    if items:
        ET.SubElement(ch, "lastBuildDate").text = max((_rfc822(i["date"], i["fallback"]) for i in items), key=lambda x: datetime.strptime(x, "%a, %d %b %Y %H:%M:%S %z"))
    for i in items:
        it = ET.SubElement(ch, "item")
        ET.SubElement(it, "title").text = i["title"]
        ET.SubElement(it, "link").text = i["link"]
        src_lines = "\n".join(f"Quelle: {s['name']} – {s['url']}" for s in i["sources"])
        ET.SubElement(it, "description").text = f"{i['description']}\n\n{src_lines}\nWebsite: {i['link']}"
        ET.SubElement(it, "guid", {"isPermaLink": "false"}).text = i["guid"]
        ET.SubElement(it, "pubDate").text = _rfc822(i["date"], i["fallback"])
        if i["sources"]:
            ET.SubElement(it, "source", {"url": i["sources"][0]["url"]}).text = i["sources"][0]["name"]
    ET.indent(rss)
    return ET.tostring(rss, encoding="utf-8", xml_declaration=True) + b"\n"
