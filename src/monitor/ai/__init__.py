from __future__ import annotations

import os

from ..config import AIConfig
from .base import AIError, Provider


def make_provider(cfg: AIConfig, env=os.environ) -> Provider | None:
    if cfg.provider == "none":
        return None
    if cfg.provider == "openai":
        from .openai_provider import OpenAIProvider
        return OpenAIProvider(cfg.model, env.get("OPENAI_API_KEY", ""))
    raise AIError(f"unbekannter AI_PROVIDER: {cfg.provider}")
