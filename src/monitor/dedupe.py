"""Duplikatschutz: automatische Bereinigung (sicher) und harte Prüfung (fail closed).

Gilt für Quellen (Belege je Ereignis/Vorhaben, Dokumente, Quellenliste), Vorhaben und Archiv (Ereignisse).
"""
from __future__ import annotations

import re
import unicodedata

from .util import canonical_url


def norm_text(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").casefold()
    return re.sub(r"[^\w]+", " ", s).strip()


def _doc_key(store, document_id: str) -> str:
    rec = store.documents.get(document_id)
    return canonical_url(rec["doc"]["url"]) if rec else document_id


def dedupe_refs(store, refs: list) -> list:
    """Entfernt Belege, die auf dasselbe Dokument (kanonische URL) zeigen; die Reihenfolge bleibt."""
    seen, out = set(), []
    for r in refs:
        k = _doc_key(store, r.document_id)
        if k in seen:
            continue
        seen.add(k)
        out.append(r)
    return out


def autofix(store) -> dict[str, int]:
    """Bereinigt eindeutige Duplikate. Gibt zurück, was geändert wurde (für Log/Tests)."""
    from .consolidate import apply_merge
    from .util import now_utc
    fixed = {"evidence": 0, "events": 0, "policies": 0}
    # 1) doppelte Belege
    for e in store.events.values():
        new = dedupe_refs(store, e.evidence)
        if len(new) != len(e.evidence):
            fixed["evidence"] += len(e.evidence) - len(new)
            e.evidence = new
    for p in store.policies.values():
        new = dedupe_refs(store, p.latest_evidence)
        if len(new) != len(p.latest_evidence):
            fixed["evidence"] += len(p.latest_evidence) - len(new)
            p.latest_evidence = new
    # 2) doppelte Ereignisse (gleiches Vorhaben, Datum, Typ, Beschreibung): ältestes bleibt, Belege wandern
    seen: dict[tuple, str] = {}
    for eid in sorted(store.events):
        e = store.events[eid]
        k = (e.policy_id, e.event_date, e.event_type, norm_text(e.description))
        if k not in seen:
            seen[k] = eid
            continue
        keep = store.events[seen[k]]
        keep.evidence = dedupe_refs(store, keep.evidence + e.evidence)
        if e.policy_id in store.policies:
            store.policies[e.policy_id].event_ids = [i for i in store.policies[e.policy_id].event_ids if i != eid]
        del store.events[eid]
        fixed["events"] += 1
    # 3) doppelte Vorhaben (gleicher Titel, gleiche Ebene): zusammenführen
    by_title: dict[tuple, str] = {}
    for pid in sorted(store.policies):
        p = store.policies[pid]
        k = (norm_text(p.title), p.government_level)
        if k in by_title:
            if all(i in store.events for i in p.event_ids) and apply_merge(store, by_title[k], pid, "automatisch: identischer Titel", "dedupe", now_utc()):
                fixed["policies"] += 1
        else:
            by_title[k] = pid
    return fixed


def problems(store, source_cfgs=None) -> list[str]:
    """Verbleibende Duplikate. Leere Liste = sauber."""
    out: list[str] = []
    canon: dict[str, str] = {}
    for did, rec in store.documents.items():
        k = canonical_url(rec["doc"]["url"])
        if k in canon and canon[k] != did:
            out.append(f"Dokument doppelt: {did} und {canon[k]}")
        canon.setdefault(k, did)
    for e in store.events.values():
        keys = [_doc_key(store, r.document_id) for r in e.evidence]
        if len(keys) != len(set(keys)):
            out.append(f"{e.id}: Quelle doppelt")
    for p in store.policies.values():
        keys = [_doc_key(store, r.document_id) for r in p.latest_evidence]
        if len(keys) != len(set(keys)):
            out.append(f"{p.id}: Quelle doppelt")
        if len(p.event_ids) != len(set(p.event_ids)):
            out.append(f"{p.id}: Ereignis doppelt")
    titles: dict[tuple, str] = {}
    for p in store.policies.values():
        k = (norm_text(p.title), p.government_level)
        if k in titles:
            out.append(f"Vorhaben doppelt: {p.id} und {titles[k]}")
        titles.setdefault(k, p.id)
    evk: dict[tuple, str] = {}
    for e in store.events.values():
        k = (e.policy_id, e.event_date, e.event_type, norm_text(e.description))
        if k in evk:
            out.append(f"Ereignis doppelt: {e.id} und {evk[k]}")
        evk.setdefault(k, e.id)
    if source_cfgs is not None:
        ids = [s.id for s in source_cfgs]
        if len(ids) != len(set(ids)):
            out.append("Quellenliste: doppelte ID")
        urls = [canonical_url(s.discovery_url) for s in source_cfgs if getattr(s, "discovery_url", None)]
        if len(urls) != len(set(urls)):
            out.append("Quellenliste: doppelte URL")
    return out
