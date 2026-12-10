from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

ROOT = Path(os.environ.get("MONITOR_ROOT", Path(__file__).resolve().parents[2]))


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    timezone: str
    scheduled_times: list[str]
    stale_after_hours: int
    backfill_from: str
    user_agent: str
    rate_limit_seconds: float
    max_html_bytes: int
    geo_terms: list[str]
    party_terms: list[str]


class SourceCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    kind: str
    discovery_url: str
    endpoint: str | None = None
    adapter: str
    enabled: bool = False
    allowed_hosts: list[str]
    note: str | None = None
    regional: bool = False  # Quelle ist ausschließlich Sachsen-Anhalt-bezogen
    verification_date: str | None = None
    terms_note: str | None = None
    archive_supported: str = "unknown"


def load_settings(root: Path = ROOT) -> Settings:
    return Settings(**yaml.safe_load((root / "config/settings.yaml").read_text("utf-8")))


def load_sources(root: Path = ROOT) -> list[SourceCfg]:
    raw = yaml.safe_load((root / "config/sources.yaml").read_text("utf-8"))
    return [SourceCfg(**s) for s in raw["sources"]]


class AIConfig(BaseModel):
    provider: str = "none"
    allow_paid: bool = False
    model: str = ""
    max_requests_per_day: int = 30
    max_requests_per_run: int = 12
    max_input_tokens_per_day: int = 120_000
    max_output_tokens_per_day: int = 30_000
    max_output_tokens_per_call: int = 8_000  # Reasoning-Tokens zählen mit
    reasoning_effort: str | None = None
    consolidation_model: str = ""
    consolidation_reasoning_effort: str | None = None
    consolidation_input_price_per_mtok: float | None = None
    consolidation_output_price_per_mtok: float | None = None
    daily_budget_usd: float | None = None
    monthly_budget_usd: float | None = None
    input_price_per_mtok: float | None = None
    output_price_per_mtok: float | None = None

    @classmethod
    def from_env(cls, env=os.environ) -> "AIConfig":
        def f(k):
            v = env.get(k, "").strip()
            return float(v) if v else None

        def i(k, d):
            v = env.get(k, "").strip()
            return int(v) if v else d

        return cls(
            provider=(env.get("AI_PROVIDER") or "none").strip().lower(),
            allow_paid=(env.get("AI_ALLOW_PAID") or "").strip().lower() in ("1", "true", "yes"),
            model=(env.get("AI_MODEL") or "").strip(),
            max_output_tokens_per_call=i("AI_MAX_OUTPUT_TOKENS_PER_CALL", 8_000),
            reasoning_effort=(env.get("AI_REASONING_EFFORT") or "").strip().lower() or None,
            consolidation_model=(env.get("AI_CONSOLIDATION_MODEL") or "").strip(),
            consolidation_reasoning_effort=(env.get("AI_CONSOLIDATION_REASONING_EFFORT") or "").strip().lower() or None,
            consolidation_input_price_per_mtok=f("AI_CONSOLIDATION_INPUT_PRICE_PER_MTOK"),
            consolidation_output_price_per_mtok=f("AI_CONSOLIDATION_OUTPUT_PRICE_PER_MTOK"),
            max_requests_per_day=i("AI_MAX_REQUESTS_PER_DAY", 30),
            max_requests_per_run=i("AI_MAX_REQUESTS_PER_RUN", 12),
            max_input_tokens_per_day=i("AI_MAX_INPUT_TOKENS_PER_DAY", 120_000),
            max_output_tokens_per_day=i("AI_MAX_OUTPUT_TOKENS_PER_DAY", 30_000),
            daily_budget_usd=f("AI_DAILY_BUDGET_USD"),
            monthly_budget_usd=f("AI_MONTHLY_BUDGET_USD"),
            input_price_per_mtok=f("AI_INPUT_PRICE_PER_MTOK"),
            output_price_per_mtok=f("AI_OUTPUT_PRICE_PER_MTOK"),
        )
