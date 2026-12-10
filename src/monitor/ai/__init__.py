from __future__ import annotations

import os

from ..config import AIConfig
from .base import AIError, Provider


def make_provider(cfg: AIConfig, env=os.environ) -> Provider | None:
    if cfg.provider == "none":
        return None
    if cfg.provider == "openai":
        from .openai_provider import OpenAIProvider
        return OpenAIProvider(cfg.model, env.get("OPENAI_API_KEY", ""), reasoning_effort=cfg.reasoning_effort,
                              consolidation_model=cfg.consolidation_model or None,
                              consolidation_effort=cfg.consolidation_reasoning_effort or cfg.reasoning_effort)
    raise AIError(f"unbekannter AI_PROVIDER: {cfg.provider}")
