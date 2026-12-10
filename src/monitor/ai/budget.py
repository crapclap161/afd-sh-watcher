"""Kostenledger und Limits. Konservative Reservierung vor jedem Call."""
from __future__ import annotations

from ..config import AIConfig
from ..util import now_utc


class BudgetExceeded(Exception):
    pass


class Budget:
    def __init__(self, cfg: AIConfig, ledger: dict, today: str | None = None):
        self.cfg, self.ledger = cfg, ledger
        self.today = today or now_utc()[:10]
        self.run_requests = 0

    def _day(self, day: str) -> dict:
        return self.ledger.setdefault(day, {"requests": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0})

    def paid_ready(self) -> str | None:
        """None = bereit, sonst Grund (kein Call)."""
        c = self.cfg
        if c.provider == "none":
            return "provider_none"
        if not c.allow_paid:
            return "paid_not_enabled"
        if not c.model:
            return "model_missing"
        if c.input_price_per_mtok is None or c.output_price_per_mtok is None:
            return "prices_unknown"
        return None

    prices: tuple[float, float] | None = None  # Überschreibung für einen einzelnen Call (z. B. anderes Modell)

    def cost(self, i: int, o: int) -> float:
        pin, pout = self.prices or (self.cfg.input_price_per_mtok or 0, self.cfg.output_price_per_mtok or 0)
        return (i * pin + o * pout) / 1_000_000

    def reserve(self, est_input: int, max_output: int) -> None:
        c, d = self.cfg, self._day(self.today)
        if self.run_requests >= c.max_requests_per_run:
            raise BudgetExceeded("run_request_limit")
        if d["requests"] + 1 > c.max_requests_per_day:
            raise BudgetExceeded("day_request_limit")
        if d["input_tokens"] + est_input > c.max_input_tokens_per_day:
            raise BudgetExceeded("day_input_token_limit")
        if d["output_tokens"] + max_output > c.max_output_tokens_per_day:
            raise BudgetExceeded("day_output_token_limit")
        est = self.cost(est_input, max_output)
        if c.daily_budget_usd is not None and d["cost_usd"] + est > c.daily_budget_usd:
            raise BudgetExceeded("day_budget")
        month = self.today[:7]
        spent = sum(v["cost_usd"] for k, v in self.ledger.items() if k.startswith(month))
        if c.monthly_budget_usd is not None and spent + est > c.monthly_budget_usd:
            raise BudgetExceeded("month_budget")
        # Reservierung sofort verbuchen (konservativ); record() korrigiert auf Istwerte
        self.run_requests += 1
        d["requests"] += 1
        d["input_tokens"] += est_input
        d["output_tokens"] += max_output
        d["cost_usd"] = round(d["cost_usd"] + est, 6)
        self._reserved = (est_input, max_output, est)

    def record(self, input_tokens: int | None, output_tokens: int | None) -> None:
        """Ersetzt die Reservierung durch Istwerte; bei unbekannt bleibt die Reservierung bestehen."""
        if input_tokens is None or output_tokens is None:
            return
        ri, ro, rc = self._reserved
        d = self._day(self.today)
        d["input_tokens"] += input_tokens - ri
        d["output_tokens"] += output_tokens - ro
        d["cost_usd"] = round(d["cost_usd"] - rc + self.cost(input_tokens, output_tokens), 6)

    def state(self) -> dict:
        d = self._day(self.today)
        return {"provider": self.cfg.provider, "model": self.cfg.model or None, "today": dict(d),
                "max_requests_per_day": self.cfg.max_requests_per_day, "ready": self.paid_ready() is None,
                "blocked_reason": self.paid_ready()}
