from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .config import Settings


def next_planned(settings: Settings, now_utc_dt: datetime) -> str:
    tz = ZoneInfo(settings.timezone)
    local = now_utc_dt.astimezone(tz)
    for dayoff in (0, 1, 2):
        d = (local + timedelta(days=dayoff)).date()
        for t in sorted(settings.scheduled_times):
            h, m = map(int, t.split(":"))
            cand = datetime(d.year, d.month, d.day, h, m, tzinfo=tz)  # Ortszeit, DST-sicher via zoneinfo
            if cand > local:
                return cand.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ")
    raise RuntimeError("unreachable")


def build_health(store, settings: Settings, run: dict | None, now_utc_dt: datetime, budget_state: dict | None) -> dict:
    run = run or {}
    last_attempt = run.get("at")
    last_success = run.get("last_success_at")
    per_source = {k: {"status": v.get("status", "never"), "last_attempt_at": v.get("last_attempt_at"),
                      "last_success_at": v.get("last_success_at"), "error": v.get("error")}
                  for k, v in sorted(store.sources_state.items())}
    return {
        "last_attempt_at": last_attempt, "last_success_at": last_success,
        "run_status": run.get("run_status"),
        "per_source_status": per_source,
        "fetched_count": run.get("fetched"), "new_docs": run.get("new_docs"), "changed_docs": run.get("changed_docs"),
        "published_news": len(store.news), "accepted_events": len(store.events),
        "pending_review_count": len(store.review), "queued_count": len(store.queue),
        "ai_requests": run.get("ai_requests"), "ai_blocked": run.get("ai_blocked"), "budget_state": budget_state,
        "scheduled_times": settings.scheduled_times, "timezone": settings.timezone,
        "next_planned_at": next_planned(settings, now_utc_dt),
        "stale_after_hours": settings.stale_after_hours, "coverage": store.coverage.get("sources", {}),
    }
