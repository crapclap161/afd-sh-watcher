"""Persistenz: deterministische JSON-Dateien, atomar geschrieben, mit Integritätsprüfung."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from . import SCHEMA_VERSION
from .models import NewsItem, Policy, PolicyEvent, SourceDocument
from .util import dumps


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _read(path: Path, default):
    return json.loads(path.read_text("utf-8")) if path.exists() else default


def year_of(date: str | None, fallback: str) -> str:
    return (date or fallback)[:4]


class IntegrityError(Exception):
    pass


class Store:
    def __init__(self, root: Path):
        self.root = Path(root)
        d = self.root / "data"
        self.news: dict[str, NewsItem] = {}
        self.policies: dict[str, Policy] = {}
        self.events: dict[str, PolicyEvent] = {}
        for f in sorted((d / "news").glob("*.json")):
            for x in _read(f, {}).get("items", []):
                n = NewsItem(**x)
                self.news[n.id] = n
        for f in sorted((d / "events").glob("*.json")):
            for x in _read(f, {}).get("items", []):
                e = PolicyEvent(**x)
                self.events[e.id] = e
        for x in _read(d / "policies" / "policies.json", {}).get("items", []):
            p = Policy(**x)
            self.policies[p.id] = p
        self.documents: dict[str, dict] = _read(d / "state" / "documents.json", {}).get("items", {})
        self.queue: list[dict] = _read(d / "state" / "queue.json", {}).get("items", [])
        self.review: list[dict] = _read(d / "review" / "review.json", {}).get("items", [])
        self.ledger: dict = _read(d / "state" / "ledger.json", {}).get("days", {})
        self.overrides: list[dict] = _read(d / "overrides.json", {}).get("items", [])
        self.sources_state: dict = _read(d / "state" / "sources.json", {}).get("items", {})
        self.coverage: dict = _read(d / "state" / "coverage.json", {}).get("items", {})

    # ---- Integrität ----
    def validate(self) -> None:
        from .dedupe import problems
        dup = problems(self)
        if dup:
            raise IntegrityError("Duplikate: " + "; ".join(dup[:5]))
        docs = self.documents
        def refs(evs, where):
            for r in evs:
                if r.document_id not in docs:
                    raise IntegrityError(f"{where}: unbekanntes Dokument {r.document_id}")
        for n in self.news.values():
            refs(n.evidence, n.id)
            for c in n.claims:
                refs(c.evidence, n.id)
            for pid in n.related_policy_ids:
                if pid not in self.policies:
                    raise IntegrityError(f"{n.id}: unbekannte Policy {pid}")
        for e in self.events.values():
            if e.policy_id not in self.policies:
                raise IntegrityError(f"{e.id}: unbekannte Policy")
            refs(e.evidence, e.id)
        for p in self.policies.values():
            for eid in p.event_ids:
                if eid not in self.events:
                    raise IntegrityError(f"{p.id}: unbekanntes Ereignis {eid}")
            if not p.event_ids:
                raise IntegrityError(f"{p.id}: ohne Ereignisse")
        for d in docs.values():
            if "example.invalid" in d["doc"]["url"]:
                raise IntegrityError("example.invalid in Daten")

    # ---- Speichern ----
    def save(self) -> None:
        from .dedupe import autofix
        autofix(self)
        self.validate()
        d = self.root / "data"
        by_year: dict[str, list] = {}
        for n in self.news.values():
            by_year.setdefault(year_of(n.published_date, n.first_seen_at), []).append(n)
        self._clear(d / "news")
        for y, items in by_year.items():
            items.sort(key=lambda n: (n.published_date or n.first_seen_at[:10], n.id), reverse=True)
            write_atomic(d / "news" / f"{y}.json", dumps({"schema_version": SCHEMA_VERSION, "items": [i.model_dump() for i in items]}))
        ev_year: dict[str, list] = {}
        for e in self.events.values():
            ev_year.setdefault(year_of(e.event_date, e.recorded_at), []).append(e)
        self._clear(d / "events")
        for y, items in ev_year.items():
            items.sort(key=lambda e: (e.event_date or "", e.id))
            write_atomic(d / "events" / f"{y}.json", dumps({"schema_version": SCHEMA_VERSION, "items": [i.model_dump() for i in items]}))
        pol = sorted(self.policies.values(), key=lambda p: p.id)
        write_atomic(d / "policies" / "policies.json", dumps({"schema_version": SCHEMA_VERSION, "items": [p.model_dump() for p in pol]}))
        write_atomic(d / "state" / "documents.json", dumps({"schema_version": SCHEMA_VERSION, "items": self.documents}))
        write_atomic(d / "state" / "queue.json", dumps({"schema_version": SCHEMA_VERSION, "items": self.queue}))
        write_atomic(d / "review" / "review.json", dumps({"schema_version": SCHEMA_VERSION, "items": self.review}))
        write_atomic(d / "state" / "ledger.json", dumps({"schema_version": SCHEMA_VERSION, "days": self.ledger}))
        write_atomic(d / "state" / "sources.json", dumps({"schema_version": SCHEMA_VERSION, "items": self.sources_state}))
        write_atomic(d / "state" / "coverage.json", dumps({"schema_version": SCHEMA_VERSION, "items": self.coverage}))
        write_atomic(d / "overrides.json", dumps({"schema_version": SCHEMA_VERSION, "items": self.overrides}))

    @staticmethod
    def _clear(directory: Path) -> None:
        if directory.exists():
            for f in directory.glob("*.json"):
                f.unlink()

    def document(self, doc_id: str) -> SourceDocument:
        return SourceDocument(**self.documents[doc_id]["doc"])
