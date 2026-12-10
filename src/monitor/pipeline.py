"""Kernpipeline: Abruf -> Filter -> (KI) -> Belegprüfung -> Status/Matching -> Speicher."""
from __future__ import annotations

import re
from datetime import date
from typing import Callable

from . import SCHEMA_VERSION
from .ai.base import CONSOLIDATE_PATH, AIError, build_input, prompt_hash
from .ai.budget import Budget, BudgetExceeded
from .config import AIConfig, Settings, SourceCfg
from .consolidate import aliases, apply_groups
from .evidence import EvidenceError, validate_claims
from .matching import match_policy
from .models import Actor, AIPolicyCandidate, AnalysisResult, EvidenceRef, NewsItem, Policy, PolicyEvent, SourceDocument
from .relevance import is_candidate
from .sources.base import RawItem
from .status import evaluate, project
from .storage import Store
from .util import canonical_url, norm_ws, now_utc, sha256

ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SUPPORT = {"official": "direct", "party": "attributed", "media": "attributed", "other": "contextual"}


def doc_id_for(url: str) -> str:
    return "doc_" + sha256(canonical_url(url))[:16]


def _norm_title(t: str) -> str:
    return re.sub(r"\W+", " ", t.lower()).strip()


def _dedupe_refs(refs: list[EvidenceRef]) -> list[EvidenceRef]:
    seen, out = set(), []
    for r in refs:
        k = (r.document_id, r.document_revision, r.locator, r.claim_id)
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out


class Pipeline:
    def __init__(self, store: Store, settings: Settings, sources: list[SourceCfg], collect: Callable,
                 provider=None, ai_cfg: AIConfig | None = None, today: str | None = None,
                 now: str | None = None, no_ai: bool = False, limit_per_source: int = 15, enrich: Callable | None = None,
                 publish_news: bool = False, refetch: Callable | None = None):
        self.store, self.settings, self.sources = store, settings, {s.id: s for s in sources}
        self.collect, self.provider = collect, provider
        self.ai_cfg = ai_cfg or AIConfig()
        self.today = today or date.today().isoformat()
        self.now = now or now_utc()
        self.no_ai = no_ai
        self.limit = limit_per_source
        self.enrich, self.publish_news, self.refetch = enrich, publish_news, refetch
        self.budget = Budget(self.ai_cfg, store.ledger, self.today)
        self.texts: dict[str, str] = {}
        self.stats = {"fetched": 0, "new_docs": 0, "changed_docs": 0, "candidates": 0, "published_news": 0,
                      "accepted_events": 0, "review_added": 0, "ai_requests": 0, "budget_stop": None,
                      "ai_blocked": None}

    # ---------------- Abruf ----------------
    def fetch_all(self) -> str:
        ok = failed = 0
        for cfg in self.sources.values():
            st = self.store.sources_state.setdefault(cfg.id, {})
            st["last_attempt_at"] = self.now
            if not cfg.enabled:
                st["status"] = "disabled"
                continue
            known = {d["doc"]["url"] for d in self.store.documents.values()
                     if d["doc"]["source_id"] == cfg.id and d["status"] != "queued"}
            try:
                items = self.collect(cfg, known)
            except Exception as e:
                st.update(status="failed", error=type(e).__name__ + (f": {e}"[:80] if str(e) else ""))
                failed += 1
                continue
            ok += 1
            st.update(status="ok", last_success_at=self.now, error=None, item_count=len(items))
            for it in items:
                self.stats["fetched"] += 1
                self._ingest(cfg, it)
        if not ok and failed:
            return "failed"
        return "partial" if failed else "ok"

    def _ingest(self, cfg: SourceCfg, it: RawItem) -> None:
        url = canonical_url(it.url)
        if "example.invalid" in url:
            return
        did = doc_id_for(url)
        chash = sha256(f"{it.title}\n{it.text}")
        old = self.store.documents.get(did)
        if old and old["doc"]["content_hash"] == chash:
            old["doc"]["last_fetched_at"] = self.now
            if old["status"] == "queued":
                self.texts[did] = it.text
            return
        doc = SourceDocument(id=did, source_id=cfg.id, url=url, title=it.title[:300], source_kind=cfg.kind,
                             published_date=it.published_date, first_seen_at=old["doc"]["first_seen_at"] if old else self.now,
                             last_fetched_at=self.now, content_hash=chash, document_number=it.document_number,
                             procedure_id=it.procedure_id)
        self.stats["changed_docs" if old else "new_docs"] += 1
        cand = is_candidate(it.title, it.text, self.settings, cfg.regional)
        self.store.documents[did] = {"doc": doc.model_dump(), "status": "queued" if cand else "filtered",
                                     "cache_key": None}
        if cand:
            self.stats["candidates"] += 1
            self.texts[did] = it.text

    # ---------------- Analyse ----------------
    def _policy_ctx(self) -> list[dict]:
        return [{"policy_id": p.id, "title": p.title, "instrument": p.instrument, "procedure_ids": p.procedure_ids}
                for p in sorted(self.store.policies.values(), key=lambda p: p.id)]

    def analyze_queue(self) -> None:
        pending = [d for d, v in sorted(self.store.documents.items()) if v["status"] == "queued"]
        if not pending:
            return
        if self.no_ai or self.provider is None:
            self.stats["ai_blocked"] = "no_ai" if self.no_ai else "provider_none"
            return
        why = self.budget.paid_ready() if self.provider.name != "fake" else None
        if why:
            self.stats["ai_blocked"] = why
            return
        for did in pending:
            ctx = self._policy_ctx()  # pro Dokument neu: im selben Lauf angelegte Vorhaben sind sofort bekannt
            ctx_hash = sha256(str(ctx))[:12]
            if did not in self.texts and self.refetch:
                try:  # nicht mehr im Feed/in der Liste: Text direkt von der bekannten URL holen
                    cfg = self.sources[self.store.documents[did]["doc"]["source_id"]]
                    text = self.refetch(cfg, self.store.documents[did]["doc"]["url"])
                    if text:
                        self.texts[did] = text
                except Exception:
                    pass
            if did not in self.texts:
                continue  # Text derzeit nicht verfügbar; bleibt in der Queue
            rec = self.store.documents[did]
            if self.enrich and len(self.texts[did]) < 1500:
                try:
                    full = self.enrich(self.sources[rec["doc"]["source_id"]], rec["doc"]["url"])
                    if full and len(full) > len(self.texts[did]):
                        self.texts[did] = full
                except Exception:  # Volltext nicht abrufbar: mit Anreißer weiterarbeiten
                    pass
            key = sha256("|".join([self.provider.name, self.provider.model, prompt_hash(), str(SCHEMA_VERSION),
                                   rec["doc"]["content_hash"], ctx_hash]))
            if rec["cache_key"] == key:
                continue
            doc_in = {"id": did, "title": rec["doc"]["title"], "source_kind": rec["doc"]["source_kind"],
                      "published_date": rec["doc"]["published_date"], "text": self.texts[did]}
            result = self._call(doc_in, ctx)
            if result == "budget":
                break
            if result is None:
                continue  # Providerfehler: Queue bleibt
            rec["cache_key"] = key
            rec["prompt_hash"] = prompt_hash()
            if isinstance(result, str):  # "invalid"
                self._to_review(did, ["invalid_ai_output"])
                continue
            self._handle(did, result)

    def _call(self, doc_in: dict, ctx: list[dict]):
        est_in = len(build_input(doc_in, ctx)) // 2 + len(prompt_hash()) + 1500
        for attempt in (1, 2):
            if self.provider.name != "fake":
                try:
                    self.budget.reserve(est_in, self.ai_cfg.max_output_tokens_per_call)
                except BudgetExceeded as e:
                    self.stats["budget_stop"] = str(e)
                    return "budget"
            self.stats["ai_requests"] += 1
            try:
                res, usage = self.provider.analyze(doc_in, ctx, self.ai_cfg.max_output_tokens_per_call)
                self.budget.record(usage.input_tokens, usage.output_tokens) if self.provider.name != "fake" else None
                return res
            except AIError as e:
                u = getattr(e, "usage", None)
                if u and self.provider.name != "fake":
                    self.budget.record(u.input_tokens, u.output_tokens)
                if str(e) == "invalid_output" and attempt == 1:
                    continue  # genau ein budgetierter Reparaturversuch (neuer Call, keine freie Reparatur)
                return "invalid" if str(e) == "invalid_output" else None
        return "invalid"

    # ---------------- Ergebnisverarbeitung ----------------
    def _to_review(self, did: str, reasons: list[str]) -> None:
        rec = self.store.documents[did]
        rec["status"] = "review"
        rid = "rev_" + sha256(did + rec["doc"]["content_hash"])[:12]
        if not any(r["id"] == rid for r in self.store.review):
            d = rec["doc"]
            self.store.review.append({"id": rid, "document_id": did, "url": d["url"], "source_id": d["source_id"],
                                      "published_date": d["published_date"], "reasons": sorted(set(reasons)),
                                      "created_at": self.now})
            self.stats["review_added"] += 1

    def _handle(self, did: str, res: AnalysisResult) -> None:
        rec = self.store.documents[did]
        doc = SourceDocument(**rec["doc"])
        text = self.texts[did]
        if res.relevance == "irrelevant":
            rec["status"] = "irrelevant"
            return
        if res.relevance == "uncertain" or res.needs_review and not (res.news or res.policy_candidates):
            self._to_review(did, ["relevance_uncertain", *res.review_reasons])
            return
        docs = {did: (doc, text)}
        meta = {"provider": self.provider.name, "model": self.provider.model, "prompt_hash": prompt_hash(),
                "schema_version": str(SCHEMA_VERSION)}
        reasons: list[str] = list(res.review_reasons) if res.needs_review else []
        published = False
        if res.news and self.publish_news:
            try:
                published |= self._publish_news(doc, docs, res)
            except EvidenceError as e:
                reasons.append(f"news:{e}")
        for i, cand in enumerate(res.policy_candidates):
            try:
                published |= self._apply_candidate(doc, docs, cand, res, meta, i)
            except EvidenceError as e:
                reasons.append(f"policy:{e}")
            except _Review as e:
                reasons.append(f"policy:{e}")
        if reasons:
            self._to_review(did, reasons)
        rec["status"] = "review" if reasons else ("published" if published else "analyzed")

    def _publish_news(self, doc: SourceDocument, docs, res: AnalysisResult) -> bool:
        n = res.news
        if res.government_level is None:
            raise EvidenceError("government_level_missing")
        if "example.invalid" in doc.url:
            raise EvidenceError("invalid_url")
        nid = "news_" + doc.id[4:]
        claims = validate_claims(n.claims, docs, nid, lambda k: SUPPORT[k])
        refs = _dedupe_refs([r for c in claims for r in c.evidence])
        summary, total = [], 0
        for c in claims:  # Zusammenfassung ausschließlich aus validierten Claims
            if total + len(c.text) + 1 > 700:
                break
            summary.append(c.text)
            total += len(c.text) + 1
        if not summary:
            raise EvidenceError("summary_too_long")
        title = norm_ws(n.title)[:200]
        pdate = doc.published_date
        # gleiche Meldung aus anderer Quelle zusammenführen
        for ex in self.store.news.values():
            if ex.id != nid and _norm_title(ex.title) == _norm_title(title) and ex.published_date == pdate:
                known = {r.document_id for r in ex.evidence}
                if doc.id not in known:
                    ex.claims += claims
                    ex.evidence = _dedupe_refs(ex.evidence + refs)
                    ex.updated_at = self.now
                return True
        old = self.store.news.get(nid)
        item = NewsItem(id=nid, title=title, summary_de=" ".join(summary), claims=claims, category=n.category,
                        region=res.region, government_level=res.government_level, published_date=pdate,
                        first_seen_at=old.first_seen_at if old else self.now, updated_at=self.now, evidence=refs,
                        revision=(old.revision + 1) if old else 1,
                        related_policy_ids=old.related_policy_ids if old else [])
        self.store.news[nid] = item
        self.stats["published_news"] += 1
        return True

    def _apply_candidate(self, doc, docs, cand: AIPolicyCandidate, res, meta, idx: int) -> bool:
        if cand.event_date is not None and not ISO_DAY.match(cand.event_date):
            raise _Review("invalid_event_date")
        if cand.ambiguity_reason and cand.existing_policy_id:
            raise _Review("ambiguous:" + cand.ambiguity_reason[:60])
        # Fehlt ein Ereignisdatum, gilt das Veröffentlichungsdatum der Quelle (Berichtsdatum, nicht geraten).
        event_date = cand.event_date or doc.published_date
        if res.government_level is None:
            raise _Review("government_level_missing")
        if cand.existing_policy_id:
            cand = cand.model_copy(update={"existing_policy_id": aliases(self.store).get(cand.existing_policy_id, cand.existing_policy_id)})
        kind, pol, why = match_policy(cand, self.store.policies)
        if kind == "review":
            raise _Review(why or "match")
        pid = pol.id if pol else "pol_" + sha256(doc.id + _norm_title(cand.title) + str(idx))[:12]
        claims = validate_claims(cand.claims, docs, f"{pid}_{doc.id[4:]}", lambda k: SUPPORT[k])
        refs = _dedupe_refs([r for c in claims for r in c.evidence])
        kinds = {docs[r.document_id][0].source_kind for r in refs if r.support in ("direct", "attributed")}
        # "amtlich" zählt nur, wenn die Quelle amtlich ist; Parteiquelle belegt nur planned
        dec = evaluate(cand.proposed_stage, cand.proposed_status, cand.instrument, event_date, kinds,
                       pol.current_status if pol else None, pol.current_stage if pol else None, self.today)
        if not dec.accepted:
            raise _Review(dec.reason or "status")
        if pol and event_date and pol.last_event_date and event_date < pol.last_event_date \
                and dec.status != pol.current_status:
            raise _Review("out_of_order_event")
        eid = "ev_" + sha256(f"{pid}|{cand.proposed_event_type}|{doc.id}|{event_date}")[:16]
        if eid in self.store.events:
            return False
        prev = pol.current_status if pol else None
        ev = PolicyEvent(id=eid, policy_id=pid, event_type=cand.proposed_event_type[:60], event_date=event_date,
                         recorded_at=self.now, description=claims[0].text[:700], claims=claims, evidence=refs,
                         previous_status=prev, resulting_status=dec.status, stage=dec.stage, origin="ai_validated",
                         analysis_metadata=meta)
        actors = [Actor(name=a.name[:120], role=a.role, evidence=refs) for a in cand.actors]
        if pol is None:
            pol = Policy(id=pid, title=norm_ws(cand.title)[:200], short_description=claims[0].text[:300],
                         geography=cand.geography, government_level=res.government_level,
                         instrument=cand.instrument, procedure_ids=sorted(set(cand.procedure_ids)), actors=actors,
                         first_event_date=event_date, current_status=dec.status, current_stage=dec.stage,
                         created_at=self.now, updated_at=self.now, event_ids=[])
            self.store.policies[pid] = pol
        else:
            have = {(a.name, a.role) for a in pol.actors}
            pol.actors += [a for a in actors if (a.name, a.role) not in have]
            pol.procedure_ids = sorted(set(pol.procedure_ids) | set(cand.procedure_ids))
        self.store.events[eid] = ev
        pol.event_ids.append(eid)
        evs = [self.store.events[i] for i in pol.event_ids]
        pol.current_status, pol.current_stage, pol.last_event_date = project(evs)
        dates = [e.event_date for e in evs if e.event_date]
        pol.first_event_date = min(dates) if dates else None
        pol.latest_evidence = sorted(evs, key=lambda e: (e.event_date or "", e.id))[-1].evidence
        pol.updated_at = self.now
        self.stats["accepted_events"] += 1
        return True

    def consolidate(self) -> None:
        """Ein KI-Aufruf, der doppelte Vorhaben erkennt; nur bei geänderter Vorhabenliste."""
        pols = self.store.policies
        if len(pols) < 2 or self.no_ai or self.provider is None:
            return
        if self.provider.name != "fake" and self.budget.paid_ready():
            return
        ids = sorted(pols)
        key = sha256("|".join(ids) + prompt_hash() + CONSOLIDATE_PATH.read_text("utf-8") + "consolidate")
        if self.store.coverage.get("_consolidated") == key:
            return
        payload = [{"policy_id": p.id, "title": p.title, "beschreibung": p.short_description, "instrument": p.instrument,
                    "ebene": p.government_level, "status": p.current_status} for p in (pols[i] for i in ids)]
        try:
            c = self.ai_cfg
            if getattr(self.provider, "consolidation_model", None):
                if c.consolidation_input_price_per_mtok is None or c.consolidation_output_price_per_mtok is None:
                    return  # anderes Modell ohne bekannte Preise: keine Kosten riskieren
                self.budget.prices = (c.consolidation_input_price_per_mtok, c.consolidation_output_price_per_mtok)
            try:
                if self.provider.name != "fake":
                    self.budget.reserve(len(str(payload)) // 2 + 800, c.max_output_tokens_per_call)
                res, usage = self.provider.consolidate(payload, c.max_output_tokens_per_call)
                if self.provider.name != "fake":
                    self.budget.record(usage.input_tokens, usage.output_tokens)
            finally:
                self.budget.prices = None
            self.stats["ai_requests"] += 1
        except BudgetExceeded as e:
            self.stats["budget_stop"] = str(e)
            return
        except (AIError, NotImplementedError):
            return
        self.stats["merged_policies"] = apply_groups(self.store, res.groups, "ai-consolidation", self.now)
        self.store.coverage["_consolidated"] = sha256("|".join(sorted(self.store.policies)) + prompt_hash() + CONSOLIDATE_PATH.read_text("utf-8") + "consolidate")

    def requeue_stale(self) -> int:
        """Dokumente, die mit einem anderen Prompt analysiert wurden, werden neu eingereiht (Prompt-Änderung)."""
        cur, n = prompt_hash(), 0
        for rec in self.store.documents.values():
            if rec["status"] in ("analyzed", "irrelevant", "review", "published") and rec.get("prompt_hash") != cur:
                rec["status"], rec["cache_key"] = "queued", None
                n += 1
        return n

    def reproject_all(self) -> None:
        for pol in self.store.policies.values():
            evs = [self.store.events[i] for i in pol.event_ids]
            pol.current_status, pol.current_stage, pol.last_event_date = project(evs)

    def run(self) -> str:
        self.reproject_all()
        if self.provider is not None and not self.no_ai:
            self.stats["requeued"] = self.requeue_stale()
        status = self.fetch_all()
        self.consolidate()  # zuerst: bereits vorhandene Doppelte bereinigen, bevor das Budget für neue Artikel verbraucht wird
        self.analyze_queue()
        self.consolidate()
        self.store.queue = sorted(d for d, v in self.store.documents.items() if v["status"] == "queued")
        return status


class _Review(Exception):
    pass
