"""Zusammenführung doppelter Vorhaben. Belege und Ereignisse bleiben erhalten; jede Zusammenführung steht als Override im Audit-Log."""
from __future__ import annotations

from .models import Actor
from .status import project
from .storage import Store
from .util import now_utc


def aliases(store: Store) -> dict[str, str]:
    """drop_id -> endgültige Ziel-ID (transitiv), aus merge-Overrides."""
    m = {o["record_id"]: o["target_id"] for o in store.overrides if o.get("action") == "merge" and o.get("target_id")}
    out = {}
    for k in m:
        t, seen = m[k], {k}
        while t in m and t not in seen:
            seen.add(t)
            t = m[t]
        out[k] = t
    return out


def apply_merge(store: Store, keep_id: str, drop_id: str, reason: str, operator: str, now: str | None = None, title: str | None = None) -> bool:
    keep, drop = store.policies.get(keep_id), store.policies.get(drop_id)
    if not keep or not drop or keep_id == drop_id or keep.government_level != drop.government_level:
        return False
    for eid in drop.event_ids:
        store.events[eid] = store.events[eid].model_copy(update={"policy_id": keep_id})
    keep.event_ids = sorted(set(keep.event_ids) | set(drop.event_ids))
    have = {(a.name, a.role) for a in keep.actors}
    keep.actors += [Actor(**a.model_dump()) for a in drop.actors if (a.name, a.role) not in have]
    keep.procedure_ids = sorted(set(keep.procedure_ids) | set(drop.procedure_ids))
    evs = [store.events[i] for i in keep.event_ids]
    keep.current_status, keep.current_stage, keep.last_event_date = project(evs)
    dates = [e.event_date for e in evs if e.event_date]
    keep.first_event_date = min(dates) if dates else None
    keep.latest_evidence = sorted(evs, key=lambda e: (e.event_date or "", e.id))[-1].evidence
    if title and title.strip():
        keep.title = title.strip()[:140]
    keep.updated_at = now or now_utc()
    del store.policies[drop_id]
    store.overrides.append({"record_id": drop_id, "target_id": keep_id, "action": "merge", "reason": reason[:300],
                            "evidence_refs": [], "operator": operator, "timestamp": now or now_utc()})
    return True


def apply_groups(store: Store, groups, operator: str, now: str | None = None) -> int:
    n, used = 0, set()
    for g in groups:
        ids = [g.canonical_id, *g.duplicate_ids]
        if any(i in used or i not in store.policies for i in ids):
            continue  # nur gültige, disjunkte Gruppen
        used.update(ids)
        for d in g.duplicate_ids:
            n += apply_merge(store, g.canonical_id, d, g.reason, operator, now, g.topic_title)
    return n
