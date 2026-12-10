"""Datenmodelle (strikt, extra=forbid)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from . import SCHEMA_VERSION

SourceKind = Literal["official", "party", "media", "other"]
Status = Literal["planned", "in_progress", "done", "rejected", "unverified"]
Stage = Literal[
    "announced", "submitted", "referred", "debated", "amended", "adopted", "promulgated",
    "effective", "implementing", "implemented", "rejected", "withdrawn", "lapsed", "repealed", "unclear",
]
Level = Literal["state", "municipal", "federal_impact"]
Instrument = Literal["law", "motion", "regulation", "budget", "administrative_measure", "other"]
Support = Literal["direct", "attributed", "contextual"]
Role = Literal["initiator", "supporter", "opponent", "decision_maker", "implementer"]
Precision = Literal["day", "month", "year"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceDocument(Strict):
    schema_version: int = SCHEMA_VERSION
    id: str
    source_id: str
    url: str
    title: str
    source_kind: SourceKind
    published_at: str | None = None
    published_date: str | None = None
    date_precision: Precision = "day"
    first_seen_at: str
    last_fetched_at: str
    content_hash: str
    document_number: str | None = None
    procedure_id: str | None = None
    link_status: Literal["ok", "restricted", "unavailable", "unknown"] = "ok"


class EvidenceRef(Strict):
    document_id: str
    document_revision: str
    locator: str | None = None
    claim_id: str
    support: Support = "direct"


class Claim(Strict):
    id: str
    text: str = Field(max_length=500)
    evidence: list[EvidenceRef] = Field(min_length=1)


class NewsItem(Strict):
    schema_version: int = SCHEMA_VERSION
    id: str
    title: str
    summary_de: str = Field(max_length=700)
    claims: list[Claim] = Field(min_length=1)
    category: str | None = None
    region: str | None = None
    government_level: Level
    published_date: str | None = None
    published_at: str | None = None
    first_seen_at: str
    updated_at: str
    evidence: list[EvidenceRef] = Field(min_length=1)
    related_policy_ids: list[str] = []
    revision: int = 1
    correction_ids: list[str] = []


class Actor(Strict):
    name: str
    role: Role
    evidence: list[EvidenceRef] = []


class PolicyEvent(Strict):
    schema_version: int = SCHEMA_VERSION
    id: str
    policy_id: str
    event_type: str
    event_date: str | None
    event_date_precision: Precision = "day"
    recorded_at: str
    description: str = Field(max_length=700)
    claims: list[Claim]
    evidence: list[EvidenceRef] = Field(min_length=1)
    previous_status: Status | None = None
    resulting_status: Status
    stage: Stage
    supersedes_event_id: str | None = None
    origin: Literal["ai_validated", "manual"]
    validation_version: int = 1
    analysis_metadata: dict[str, str] = {}


class Policy(Strict):
    schema_version: int = SCHEMA_VERSION
    id: str
    title: str
    short_description: str
    category: str | None = None
    geography: str | None = None
    government_level: Level
    instrument: Instrument
    procedure_ids: list[str] = []
    actors: list[Actor] = []
    first_event_date: str | None = None
    current_status: Status
    current_stage: Stage
    last_event_date: str | None = None
    latest_evidence: list[EvidenceRef] = []
    event_ids: list[str] = []
    related_policy_ids: list[str] = []
    created_at: str
    updated_at: str


# ---------- KI-Ausgabeschema (keine URL-Felder; keine Defaults wegen strict structured output) ----------
class AIEvidence(Strict):
    document_id: str
    locator: str | None
    exact_support_span: str


class AIClaim(Strict):
    text: str
    evidence: list[AIEvidence]


class AINews(Strict):
    title: str
    summary_de: str
    category: str | None
    claims: list[AIClaim]


class AIActor(Strict):
    name: str
    role: Role


class AIPolicyCandidate(Strict):
    existing_policy_id: str | None
    title: str
    instrument: Instrument
    geography: str | None
    procedure_ids: list[str]
    actors: list[AIActor]
    proposed_event_type: str
    event_date: str | None
    proposed_stage: Stage
    proposed_status: Status
    claims: list[AIClaim]
    ambiguity_reason: str | None


class AnalysisResult(Strict):
    relevance: Literal["relevant", "irrelevant", "uncertain"]
    relevance_reason: str
    region: str | None
    government_level: Level | None
    news: AINews | None
    policy_candidates: list[AIPolicyCandidate]
    needs_review: bool
    review_reasons: list[str]


class MergeGroup(Strict):
    canonical_id: str
    topic_title: str
    duplicate_ids: list[str]
    reason: str


class ConsolidationResult(Strict):
    groups: list[MergeGroup]
