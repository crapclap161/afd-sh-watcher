"""Statusmaschine (deterministisch, Python-Code). Siehe Spezifikation Abschnitt 10."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .models import PolicyEvent

STAGE_ORDER = ["announced", "submitted", "referred", "debated", "amended", "adopted", "promulgated",
               "effective", "implementing", "implemented", "rejected", "withdrawn", "lapsed", "repealed", "unclear"]
STAGE_STATUS = {
    "announced": "planned", "submitted": "in_progress", "referred": "in_progress", "debated": "in_progress",
    "amended": "in_progress", "adopted": "in_progress", "promulgated": "in_progress",
    "effective": "done", "implementing": "in_progress", "implemented": "done",
    "rejected": "rejected", "withdrawn": "rejected", "lapsed": "rejected", "repealed": None, "unclear": "unverified",
}
LAW_LIKE = {"law", "regulation", "budget"}


@dataclass
class Decision:
    accepted: bool
    status: str | None = None
    stage: str | None = None
    reason: str | None = None


def review(reason: str) -> Decision:
    return Decision(False, reason=reason)


def evaluate(stage: str, proposed_status: str, instrument: str, event_date: str | None,
             kinds: set[str], current_status: str | None, current_stage: str | None,
             today: str | None = None) -> Decision:
    """kinds: Quellenarten der direkten Belege (official/party/media/other)."""
    today = today or date.today().isoformat()
    mapped = STAGE_STATUS[stage]
    if stage == "repealed":
        if current_status != "done" or "official" not in kinds:
            return review("repeal_needs_official_evidence_for_done_policy")
        return Decision(True, "done", "repealed")
    if mapped != proposed_status:
        return review("status_stage_mismatch")
    if stage == "unclear" or mapped == "unverified":
        return Decision(True, "unverified", "unclear") if current_status in (None, "unverified") \
            else review("downgrade_to_unverified")
    if event_date is None:
        return review("status_change_without_date")
    status = mapped
    if stage == "effective":
        if event_date > today:
            stage, status = "promulgated", "in_progress"  # Inkrafttreten liegt in der Zukunft
        elif instrument not in LAW_LIKE:
            return review("effective_not_applicable_to_instrument")
    # Belegregeln
    if "official" not in kinds and status in ("in_progress", "done"):
        # Nur Medien-/Parteibeleg: höchstens "In Arbeit" (in der Oberfläche als unbestätigt gekennzeichnet).
        # "Umgesetzt" und "Gescheitert" brauchen einen amtlichen Beleg.
        if current_status not in (None, "planned", "unverified", "in_progress"):
            return review("media_only_after_official_status")
        if status == "done":
            return Decision(True, "in_progress", "implementing", reason="media_done_capped_in_progress")
        return Decision(True, "in_progress", stage, reason="media_only_in_progress")
    if status == "planned" and not kinds:
        return review("planned_needs_evidence")
    if status in ("in_progress", "done", "rejected") and "official" not in kinds:
        return review("status_needs_official_evidence")
    # Übergänge
    if current_status == "rejected" and status != "rejected":
        return review("revival_of_rejected_needs_review")
    if current_status == "done" and status in ("planned", "in_progress", "rejected"):
        return review("regression_from_done")
    if current_status in ("in_progress", "done") and status == "planned":
        # Neue Ankündigung zum selben Thema ändert den bestehenden Status nicht (kein Rückschritt), wird aber als Ereignis erfasst.
        return Decision(True, current_status, current_stage or stage, reason="topic_update_no_status_change")
    return Decision(True, status, stage)


def sort_key(e: PolicyEvent):
    return (e.event_date or "9999-12-31", STAGE_ORDER.index(e.stage), e.id)


def project(events: list[PolicyEvent]) -> tuple[str, str, str | None]:
    """(status, stage, last_event_date) als Projektion der akzeptierten Ereignisse."""
    if not events:
        return "unverified", "unclear", None
    ev = sorted(events, key=sort_key)
    known = [e for e in ev if e.resulting_status != "unverified"]
    last = (known or ev)[-1]  # "Unklar" überstimmt nie einen belegten Status desselben Themas
    return last.resulting_status, last.stage, last.event_date
