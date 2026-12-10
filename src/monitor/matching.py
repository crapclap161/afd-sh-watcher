"""Zuordnung Kandidat -> Vorhaben. Nur eindeutige Vorgangs-IDs führen automatisch zum Merge."""
from __future__ import annotations

from difflib import SequenceMatcher

from .models import AIPolicyCandidate, Policy


def match_policy(cand: AIPolicyCandidate, policies: dict[str, Policy]) -> tuple[str, Policy | None, str | None]:
    """-> ('existing'|'new'|'review', policy, reason)"""
    if cand.existing_policy_id:
        p = policies.get(cand.existing_policy_id)
        if p is None:
            return "review", None, "unknown_policy_id"
        if p.instrument != cand.instrument:
            return "review", None, "instrument_mismatch"
        return "existing", p, None
    if cand.procedure_ids:
        hits = [p for p in policies.values() if set(p.procedure_ids) & set(cand.procedure_ids)]
        if len(hits) == 1 and hits[0].instrument == cand.instrument:
            return "existing", hits[0], None
        if hits:
            return "review", None, "ambiguous_procedure_match"
    t = cand.title.lower()
    for p in policies.values():
        if p.instrument == cand.instrument and SequenceMatcher(None, t, p.title.lower()).ratio() >= 0.8:
            return "review", None, "title_similarity_only"
    return "new", None, None
