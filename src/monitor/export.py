"""Export: dist/ mit statischer Website, JSON, CSV und RSS. Läuft ohne Netzwerk und Secrets."""
from __future__ import annotations

import csv
import io
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from . import SCHEMA_VERSION
from .config import ROOT, Settings, SourceCfg
from .health import build_health
from .rss import build_feed
from .storage import Store, write_atomic
from .util import dumps

STATUS_DE = {"planned": "Geplant", "in_progress": "In Arbeit", "done": "Umgesetzt", "rejected": "Gescheitert",
             "unverified": "Unklar"}


def csv_safe(v) -> str:
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def to_csv(rows: list[dict], cols: list[str]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for r in rows:
        w.writerow([csv_safe(r.get(c)) for c in cols])
    return buf.getvalue()


def hidden_ids(store: Store) -> set[str]:
    return {o["record_id"] for o in store.overrides if o.get("action") in ("reject", "redact")}


def _srcs(store: Store, refs) -> list[dict]:
    seen, out = set(), []
    for r in refs:
        if r.document_id in seen or r.document_id not in store.documents:
            continue
        seen.add(r.document_id)
        d = store.documents[r.document_id]["doc"]
        out.append({"url": d["url"], "name": d["title"][:120] or d["source_id"]})
    return out


def build(store: Store, settings: Settings, sources: list[SourceCfg], out: Path, base_url: str,
          run: dict | None = None, budget_state: dict | None = None, site_dir: Path | None = None,
          now: datetime | None = None) -> None:
    now = now or datetime.now(timezone.utc)
    base_url = base_url.rstrip("/") + "/"
    store.validate()
    hide = hidden_ids(store)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(site_dir or ROOT / "site", out)
    data = out / "data"
    news = sorted((n for n in store.news.values() if n.id not in hide),
                  key=lambda n: (n.published_date or n.first_seen_at[:10], n.id), reverse=True)
    events = sorted((e for e in store.events.values() if e.id not in hide), key=lambda e: (e.event_date or "", e.id))
    pols = sorted(store.policies.values(), key=lambda p: (p.last_event_date or "", p.id), reverse=True)
    used_docs = {r.document_id for n in news for r in n.evidence} | {r.document_id for e in events for r in e.evidence}
    docs = {k: {f: v["doc"][f] for f in ("id", "url", "title", "source_id", "source_kind", "published_date", "link_status")}
            for k, v in store.documents.items() if k in used_docs}
    news_y: dict[str, list] = {}
    for n in news:
        news_y.setdefault((n.published_date or n.first_seen_at)[:4], []).append(n.model_dump())
    ev_y: dict[str, list] = {}
    for e in events:
        ev_y.setdefault((e.event_date or e.recorded_at)[:4], []).append(e.model_dump())
    health = build_health(store, settings, run, now, budget_state)
    src_pub = []
    for s in sources:
        st = store.sources_state.get(s.id, {})
        src_pub.append({"id": s.id, "name": s.name, "kind": s.kind, "discovery_url": s.discovery_url,
                        "enabled": s.enabled, "status": st.get("status", "disabled" if not s.enabled else "never"),
                        "last_attempt_at": st.get("last_attempt_at"), "last_success_at": st.get("last_success_at"),
                        "error": st.get("error"), "note": s.note, "terms_note": s.terms_note,
                        "verification_date": s.verification_date, "archive_supported": s.archive_supported})
    manifest = {"schema_version": SCHEMA_VERSION, "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "title": settings.title, "news_years": sorted(news_y, reverse=True), "event_years": sorted(ev_y, reverse=True),
                "counts": {"news": len(news), "policies": len(pols), "events": len(events),
                           "review": len(store.review),
                           "by_status": {k: sum(1 for p in pols if p.current_status == k) for k in STATUS_DE}},
                "backfill_from": settings.backfill_from}
    w = lambda name, obj: write_atomic(data / name, dumps(obj))  # noqa: E731
    w("manifest.json", manifest)
    for y, items in news_y.items():
        w(f"news-{y}.json", {"schema_version": SCHEMA_VERSION, "items": items})
    for y, items in ev_y.items():
        w(f"events-{y}.json", {"schema_version": SCHEMA_VERSION, "items": items})
    w("policies.json", {"schema_version": SCHEMA_VERSION, "items": [p.model_dump() for p in pols]})
    w("documents.json", {"schema_version": SCHEMA_VERSION, "items": docs})
    w("review.json", {"schema_version": SCHEMA_VERSION, "items": store.review})
    w("sources.json", {"schema_version": SCHEMA_VERSION, "items": src_pub})
    w("health.json", health)
    # CSV
    nrows = [{"id": n.id, "datum": n.published_date, "titel": n.title, "zusammenfassung": n.summary_de,
              "ebene": n.government_level, "kategorie": n.category,
              "quellen": " | ".join(s["url"] for s in _srcs(store, n.evidence))} for n in news]
    write_atomic(out / "news.csv", to_csv(nrows, ["id", "datum", "titel", "zusammenfassung", "ebene", "kategorie", "quellen"]))
    prow = [{"id": p.id, "titel": p.title, "status": p.current_status, "stufe": p.current_stage, "ebene": p.government_level,
             "instrument": p.instrument, "letztes_ereignis": p.last_event_date,
             "quellen": " | ".join(s["url"] for s in _srcs(store, p.latest_evidence))} for p in pols]
    write_atomic(out / "policies.csv", to_csv(prow, ["id", "titel", "status", "stufe", "ebene", "instrument", "letztes_ereignis", "quellen"]))
    erow = [{"id": e.id, "vorhaben": e.policy_id, "datum": e.event_date, "typ": e.event_type, "stufe": e.stage,
             "status": e.resulting_status, "beschreibung": e.description,
             "quellen": " | ".join(s["url"] for s in _srcs(store, e.evidence))} for e in events]
    write_atomic(out / "events.csv", to_csv(erow, ["id", "vorhaben", "datum", "typ", "stufe", "status", "beschreibung", "quellen"]))
    # RSS
    limit = 100
    nf = [{"guid": n.id, "title": n.title, "link": base_url + "index.html#" + n.id, "description": n.summary_de,
           "date": n.published_date, "fallback": n.first_seen_at, "sources": _srcs(store, n.evidence)} for n in news[:limit]]
    write_atomic(out / "feed.xml", build_feed(settings.title + " – Meldungen", base_url, "Meldungen mit direktem AfD-Bezug in Sachsen-Anhalt, jeweils mit Originalquelle.", nf, base_url + "feed.xml").decode())
    pf = [{"guid": p.id, "title": p.title, "link": base_url + "policies.html?id=" + p.id,
           "description": f"Neues Vorhaben. Status: {STATUS_DE[p.current_status]}. {p.short_description}",
           "date": p.first_event_date, "fallback": p.created_at, "sources": _srcs(store, p.latest_evidence)} for p in pols[:limit]]
    write_atomic(out / "policies.xml", build_feed(settings.title + " – Vorhaben", base_url, "Neu erfasste Vorhaben.", pf, base_url + "policies.xml").decode())
    uf = [{"guid": e.id, "title": f"{store.policies[e.policy_id].title}: {STATUS_DE[e.resulting_status]} ({e.stage})",
           "link": base_url + "policies.html?id=" + e.policy_id, "description": e.description,
           "date": e.event_date, "fallback": e.recorded_at, "sources": _srcs(store, e.evidence)} for e in reversed(events[-limit:])]
    write_atomic(out / "updates.xml", build_feed(settings.title + " – Statusänderungen", base_url, "Statusereignisse zu Vorhaben.", uf, base_url + "updates.xml").decode())
    write_atomic(out / ".nojekyll", "")
    # Basis-URL für Autodiscovery/Footer: nur in Feeds; die Seiten bleiben relativ.
    write_atomic(out / "data" / "site.json", dumps({"base_url": base_url, "repo_url": "https://github.com/crapclap161/afd-sh-watcher"}))


def validate_dist(out: Path) -> list[str]:
    """Prüft JSON/XML/Links des Builds. Liefert Fehlerliste."""
    import xml.etree.ElementTree as ET
    errs = []
    for f in out.rglob("*.json"):
        try:
            json.loads(f.read_text("utf-8"))
        except Exception as e:
            errs.append(f"{f}: {e}")
    for f in out.glob("*.xml"):
        try:
            ET.parse(f)
        except Exception as e:
            errs.append(f"{f}: {e}")
    return errs
