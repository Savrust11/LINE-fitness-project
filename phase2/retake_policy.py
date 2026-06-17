"""
retake_policy.py - Cooldown + max-attempts logic for re-takes.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from phase2.config_phase2 import RETAKE_COOLDOWN_DAYS, MAX_ATTEMPTS
from phase2 import session_store


@dataclass
class RetakeDecision:
    allowed: bool
    reason: str  # "ok" | "cooldown" | "max_attempts" | "in_progress"
    next_retake_date: str | None = None
    attempts_used: int = 0
    remaining_attempts: int = 0


def evaluate(line1_user_id: str) -> RetakeDecision:
    """Decide whether the user is allowed to start a new session."""
    sessions = session_store.list_sessions_by_user(line1_user_id)

    # In-progress session (registered/submitted but not yet resolved)
    in_progress = [
        s for s in sessions
        if s.get("status") in ("registered", "submitted")
    ]
    if in_progress:
        return RetakeDecision(
            allowed=False,
            reason="in_progress",
            attempts_used=len(sessions),
            remaining_attempts=max(0, MAX_ATTEMPTS - len(sessions)),
        )

    # Already passed
    if any(s.get("status") == "passed" for s in sessions):
        return RetakeDecision(
            allowed=False,
            reason="already_passed",
            attempts_used=len(sessions),
            remaining_attempts=0,
        )

    # Max attempts reached
    if len(sessions) >= MAX_ATTEMPTS:
        return RetakeDecision(
            allowed=False,
            reason="max_attempts",
            attempts_used=len(sessions),
            remaining_attempts=0,
        )

    # Cooldown check based on most recent failed session
    failed = [s for s in sessions if s.get("status") == "failed"]
    if failed:
        latest = max(failed, key=lambda s: s.get("result_delivered_at") or s.get("created_at", ""))
        last_ts = latest.get("result_delivered_at") or latest.get("created_at")
        if last_ts:
            last_dt = datetime.fromisoformat(last_ts)
            next_dt = last_dt + timedelta(days=RETAKE_COOLDOWN_DAYS)
            if datetime.now(last_dt.tzinfo) < next_dt:
                return RetakeDecision(
                    allowed=False,
                    reason="cooldown",
                    next_retake_date=next_dt.strftime("%Y-%m-%d"),
                    attempts_used=len(sessions),
                    remaining_attempts=max(0, MAX_ATTEMPTS - len(sessions)),
                )

    return RetakeDecision(
        allowed=True,
        reason="ok",
        attempts_used=len(sessions),
        remaining_attempts=max(0, MAX_ATTEMPTS - len(sessions) - 1),
    )
