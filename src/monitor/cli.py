"""Kommandozeile: python -m monitor.cli <befehl>"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from . import models
from . import sources as source_mod
from .ai import make_provider
from .ai.base import AIError
from .config import ROOT, AIConfig, load_settings, load_sources
from .export import build, validate_dist
from .fetch import Fetcher
from .pipeline import Pipeline
from .storage import IntegrityError, Store
from .util import dumps, now_utc


class Override(BaseModel):
    model_config = ConfigDict(extra="forbid")
    record_id: str
    action: str
    reason: str
    evidence_refs: list[str] = []
    target_id: str | None = None
    operator: str
    timestamp: str


def _summary(text: str) -> None:
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(text + "\n")


def cmd_validate(root: Path) -> int:
    try:
        store = Store(root)
        store.validate()
        for o in store.overrides:
            Override(**o)
            if o["action"] not in ("approve", "reject", "correct", "merge", "split", "redact"):
                raise ValueError("override action")
    except (IntegrityError, ValueError, Exception) as e:  # noqa: BLE001
        print(f"FEHLER Validierung: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    print(f"OK: {len(store.news)} Meldungen, {len(store.policies)} Vorhaben, {len(store.events)} Ereignisse")
    return 0


def cmd_schemas(root: Path) -> int:
    out = root / "schemas"
    out.mkdir(exist_ok=True)
    for name, m in {"source": models.SourceDocument, "news": models.NewsItem, "policy": models.Policy,
                    "event": models.PolicyEvent, "analysis": models.AnalysisResult}.items():
        (out / f"{name}.schema.json").write_text(dumps(m.model_json_schema()), "utf-8")
    print("Schemas geschrieben")
    return 0


def cmd_verify(root: Path, only: str | None) -> int:
    settings = load_settings(root)
    f = Fetcher(settings.user_agent, settings.rate_limit_seconds, settings.max_html_bytes)
    rc = 0
    for cfg in load_sources(root):
        if only and cfg.id != only:
            continue
        if not cfg.endpoint:
            print(f"{cfg.id}: kein Endpunkt ({'deaktiviert' if not cfg.enabled else 'FEHLT'})")
            continue
        try:
            items = source_mod.collect(f, cfg, set(), 3)
            print(f"{cfg.id}: OK, {len(items)} Beispiel-Einträge geparst (Enabled={cfg.enabled})")
        except Exception as e:  # noqa: BLE001
            print(f"{cfg.id}: FEHLER {type(e).__name__}: {e}")
            rc = 1 if cfg.enabled else rc
    return rc


def _coverage(store: Store, settings, srcs) -> None:
    cov = {}
    for s in srcs:
        ds = sorted(d["doc"]["published_date"] for d in store.documents.values()
                    if d["doc"]["source_id"] == s.id and d["doc"]["published_date"])
        cov[s.id] = {"desired_from": settings.backfill_from, "checked_from": ds[0] if ds else None,
                     "checked_to": ds[-1] if ds else None, "documents": sum(1 for d in store.documents.values() if d["doc"]["source_id"] == s.id),
                     "archive": s.archive_supported if s.enabled else "Quelle deaktiviert",
                     "gaps": "Vollständigkeit nicht garantiert; Zeitraum vor dem ersten Abruf nicht geprüft."
                     if s.enabled else "Nicht geprüft."}
    store.coverage["sources"] = cov


def cmd_update(root: Path, dry_run: bool, no_ai: bool, date_from: str | None = None, date_to: str | None = None,
               limit: int = 15) -> int:
    settings, srcs = load_settings(root), load_sources(root)
    store = Store(root)
    fetcher = Fetcher(settings.user_agent, settings.rate_limit_seconds, settings.max_html_bytes)

    def collect(cfg, known):
        items = source_mod.collect(fetcher, cfg, known, limit)
        return [i for i in items if (not date_from or (i.published_date or "9999") >= date_from)
                and (not date_to or (i.published_date or "0000") <= date_to)]

    ai_cfg = AIConfig.from_env()
    provider, perr = None, None
    if not no_ai and not dry_run:
        try:
            provider = make_provider(ai_cfg)
        except AIError as e:
            perr = str(e)
    pipe = Pipeline(store, settings, srcs, collect, provider, ai_cfg, no_ai=no_ai or dry_run, limit_per_source=limit,
                    enrich=lambda cfg, url: source_mod.article_text(fetcher, cfg, url) if cfg.adapter == "rss" else None,
                    refetch=lambda cfg, url: source_mod.fetch_text(fetcher, cfg, url))
    status = pipe.run()
    st = pipe.stats
    if perr:
        st["ai_blocked"] = perr
    prev_ok = store.coverage.get("_run", {}).get("last_success_at")
    at = now_utc()
    run = {"at": at, "run_status": status, "last_success_at": at if status in ("ok", "partial") else prev_ok,
           "fetched": st["fetched"], "new_docs": st["new_docs"], "changed_docs": st["changed_docs"],
           "ai_requests": st["ai_requests"], "ai_blocked": st["ai_blocked"]}
    store.coverage["_run"] = run
    _coverage(store, settings, srcs)
    msg = (f"Lauf {status}: {st['fetched']} abgerufen, {st['new_docs']} neu, {st['changed_docs']} geändert, "
           f"{st['candidates']} Kandidaten, {st['published_news']} Meldungen, {st['accepted_events']} Ereignisse, "
           f"{st['review_added']} Review, {st['ai_requests']} KI-Anfragen, KI blockiert: {st['ai_blocked']}, Budget-Stopp: {st['budget_stop']}")
    print(msg + (" [dry-run, nichts gespeichert]" if dry_run else ""))
    _summary("### Update\n" + msg)
    if not dry_run:
        store.save()
    return 0


def cmd_should_run(root: Path, now: datetime | None = None) -> int:
    """Guard für UTC-Cron-Kandidaten: läuft nur im 2-Stunden-Fenster nach 09/15/21 Uhr Ortszeit
    und höchstens einmal pro Fenster (verspätete Runs werden nicht verworfen, solange sie im Fenster liegen)."""
    from zoneinfo import ZoneInfo
    settings = load_settings(root)
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(ZoneInfo(settings.timezone))
    starts = [int(t.split(":")[0]) for t in settings.scheduled_times]
    in_window = any(h <= local.hour < h + 2 for h in starts)
    last = Store(root).coverage.get("_run", {}).get("at")
    recent = bool(last) and (now - datetime.fromisoformat(last.replace("Z", "+00:00"))).total_seconds() < 3 * 3600
    ok = in_window and not recent
    print("true" if ok else "false")
    return 0


def cmd_build(root: Path, base_url: str, out: Path) -> int:
    settings, srcs = load_settings(root), load_sources(root)
    store = Store(root)
    ai_cfg = AIConfig.from_env()
    from .ai.budget import Budget
    run = store.coverage.get("_run")
    build(store, settings, srcs, out, base_url, run, Budget(ai_cfg, store.ledger).state())
    errs = validate_dist(out)
    if errs:
        print("\n".join(errs), file=sys.stderr)
        return 3
    print(f"Build OK -> {out}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="monitor")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify-sources"); v.add_argument("--source")
    for name in ("update", "backfill"):
        u = sub.add_parser(name)
        u.add_argument("--dry-run", action="store_true"); u.add_argument("--no-ai", action="store_true")
        u.add_argument("--limit", type=int, default=15)
        if name == "backfill":
            u.add_argument("--from", dest="from_"); u.add_argument("--to"); u.add_argument("--source"); u.add_argument("--resume", action="store_true")
    sub.add_parser("validate"); sub.add_parser("schemas"); sub.add_parser("should-run")
    b = sub.add_parser("build"); b.add_argument("--base-url", default=os.environ.get("BASE_URL", "http://localhost:8000/"))
    b.add_argument("--out", default=str(ROOT / "dist"))
    a = ap.parse_args(argv)
    root = ROOT
    if a.cmd == "verify-sources":
        return cmd_verify(root, a.source)
    if a.cmd == "update":
        return cmd_update(root, a.dry_run, a.no_ai, limit=a.limit)
    if a.cmd == "backfill":
        for d in (a.from_, a.to):
            if d:
                datetime.strptime(d, "%Y-%m-%d")
        return cmd_update(root, a.dry_run, a.no_ai, a.from_, a.to, a.limit)
    if a.cmd == "should-run":
        return cmd_should_run(root)
    if a.cmd == "validate":
        return cmd_validate(root)
    if a.cmd == "schemas":
        return cmd_schemas(root)
    if a.cmd == "build":
        return cmd_build(root, a.base_url, Path(a.out))
    return 1


if __name__ == "__main__":
    sys.exit(main())
