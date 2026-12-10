"""Offline-Provider für Tests: liefert vorab konfigurierte Ergebnisse je document_id."""
from __future__ import annotations

from ..models import AnalysisResult, ConsolidationResult
from .base import AIError, Provider, Usage


class FakeProvider(Provider):
    name = "fake"
    model = "fake-1"

    def __init__(self, results: dict | None = None, default: AnalysisResult | dict | Exception | None = None):
        self.results = results or {}
        self.default = default
        self.calls: list[str] = []
        self.consolidation: dict | None = None

    def analyze(self, doc, candidates, max_output_tokens):
        self.calls.append(doc["id"])
        r = self.results.get(doc["id"], self.default)
        if isinstance(r, list):  # Sequenz von Antworten (z.B. Reparaturversuch)
            r = r.pop(0) if r else self.default
        if isinstance(r, Exception):
            raise r
        if r is None:
            raise AIError("no fake result")
        if isinstance(r, dict):
            try:
                r = AnalysisResult(**r)
            except Exception as e:  # ungültiges JSON/Schema
                raise AIError("invalid_output") from e
        return r, Usage(100, 50)

    def consolidate(self, policies, max_output_tokens):
        self.calls.append("consolidate")
        return ConsolidationResult(**(self.consolidation or {"groups": []})), Usage(100, 50)
