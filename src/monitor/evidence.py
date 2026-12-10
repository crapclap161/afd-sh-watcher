"""Belegprüfung, fail closed."""
from __future__ import annotations

from .models import AIClaim, Claim, EvidenceRef, SourceDocument
from .util import norm_ws


class EvidenceError(Exception):
    pass


def validate_claims(ai_claims: list[AIClaim], docs: dict[str, tuple[SourceDocument, str]],
                    prefix: str, support_for_kind) -> list[Claim]:
    """docs: document_id -> (Dokument, abgerufener Text). Jede Spanne muss im Text vorkommen."""
    if not ai_claims:
        raise EvidenceError("no_claims")
    out = []
    for i, c in enumerate(ai_claims, 1):
        if not c.text.strip() or not c.evidence:
            raise EvidenceError("claim_without_evidence")
        cid = f"{prefix}_c{i}"
        refs = []
        for ev in c.evidence:
            if ev.document_id not in docs:
                raise EvidenceError("unknown_document_id")
            doc, text = docs[ev.document_id]
            span = norm_ws(ev.exact_support_span)
            if len(span) < 8 or span not in norm_ws(text):
                raise EvidenceError("span_not_in_document")
            refs.append(EvidenceRef(document_id=doc.id, document_revision=doc.content_hash,
                                    locator=ev.locator, claim_id=cid, support=support_for_kind(doc.source_kind)))
        out.append(Claim(id=cid, text=c.text.strip(), evidence=refs))
    return out
