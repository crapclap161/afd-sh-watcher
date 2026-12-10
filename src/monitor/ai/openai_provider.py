"""OpenAI-Anbindung (Responses API mit strukturierter Ausgabe). Nur in Actions/CLI, nie im Browser."""
from __future__ import annotations

from ..models import AnalysisResult, ConsolidationResult
from .base import CONSOLIDATE_PATH, AIError, Provider, Usage, build_consolidation_input, build_input, load_prompt


class OpenAIProvider(Provider):
    name = "openai"

    def __init__(self, model: str, api_key: str, client=None):
        if not model:
            raise AIError("AI_MODEL fehlt")
        if not api_key and client is None:
            raise AIError("OPENAI_API_KEY fehlt")
        self.model = model
        if client is None:
            from openai import OpenAI
            client = OpenAI(api_key=api_key, timeout=60, max_retries=0)
        self.client = client

    def _parse(self, instructions: str, payload: str, fmt, max_output_tokens: int):
        try:
            resp = self.client.responses.parse(model=self.model, instructions=instructions, input=payload,
                                               text_format=fmt, max_output_tokens=max_output_tokens, store=False)
        except Exception as e:  # Netzwerk, Auth, Limits: nur Typ melden, nie Inhalte/Keys
            raise AIError(f"provider_error:{type(e).__name__}") from e
        usage = Usage(getattr(resp.usage, "input_tokens", 0) or 0, getattr(resp.usage, "output_tokens", 0) or 0)
        parsed = getattr(resp, "output_parsed", None)
        if parsed is None:
            err = AIError("invalid_output")
            err.usage = usage  # type: ignore[attr-defined]
            raise err
        return parsed, usage

    def analyze(self, doc, candidates, max_output_tokens):
        return self._parse(load_prompt(), build_input(doc, candidates), AnalysisResult, max_output_tokens)

    def consolidate(self, policies, max_output_tokens):
        return self._parse(CONSOLIDATE_PATH.read_text("utf-8"), build_consolidation_input(policies), ConsolidationResult, max_output_tokens)
