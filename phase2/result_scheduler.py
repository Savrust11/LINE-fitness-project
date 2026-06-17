"""
result_scheduler.py - 30-minute delayed result delivery via APScheduler.

Jobs are persisted in storage/jobs.db (SQLite) so pending deliveries
survive server restarts.
"""

import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore

from phase2.config_phase2 import (
    JOBS_DB,
    RESULT_DELAY_MINUTES,
    RETAKE_COOLDOWN_DAYS,
    ensure_storage_dir,
)
from phase2 import session_store, line_push

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None


def get_scheduler() -> BackgroundScheduler:
    global _scheduler
    if _scheduler is None:
        ensure_storage_dir()
        _scheduler = BackgroundScheduler(
            jobstores={"default": SQLAlchemyJobStore(url=f"sqlite:///{JOBS_DB}")},
            timezone="Asia/Tokyo",
        )
        _scheduler.start()
        logger.info("APScheduler started (jobstore=%s)", JOBS_DB)
    return _scheduler


def schedule_result_delivery(session_token: str, submitted_at: datetime | None = None) -> None:
    """Schedule a result-delivery job at submitted_at + RESULT_DELAY_MINUTES."""
    scheduler = get_scheduler()
    if submitted_at is None:
        submitted_at = datetime.now(timezone.utc).astimezone()
    run_at = submitted_at + timedelta(minutes=RESULT_DELAY_MINUTES)

    scheduler.add_job(
        func=send_result,
        trigger="date",
        run_date=run_at,
        args=[session_token],
        id=f"result_{session_token}",
        replace_existing=False,
        misfire_grace_time=3600,
    )
    logger.info("Scheduled result delivery for %s at %s", session_token, run_at)


def send_result(session_token: str) -> None:
    """Top-level job target. Imported by APScheduler from this module path."""
    session = session_store.get_session(session_token)
    if session is None:
        logger.error("send_result: session not found: %s", session_token)
        return

    user_id = session["line1_user_id"]
    result = session.get("result") or {}

    if result.get("passed"):
        _deliver_pass(session_token, user_id, session)
    else:
        _deliver_fail(session_token, user_id, result)


def _deliver_pass(session_token: str, user_id: str, session: dict) -> None:
    # Lazy import to avoid circulars at module load
    from phase2 import contract_service

    try:
        contract = contract_service.create_contract(
            user_id=user_id,
            display_name=session.get("display_name", ""),
        )
    except Exception as exc:
        logger.exception("Contract creation failed: %s", exc)
        line_push.send_admin_alert(
            "contract_error",
            session.get("display_name", ""),
            user_id,
            f"CloudSign error: {exc}",
        )
        session_store.update_session(
            session_token,
            {"status": "contract_error"},
        )
        return

    ok = line_push.send_pass_result(user_id, contract["sign_url"])
    session_store.update_session(
        session_token,
        {
            "status": "passed" if ok else "result_delivery_failed",
            "contract_document_id": contract["document_id"],
            "contract_url": contract["sign_url"],
            "result_delivered_at": datetime.now(timezone.utc).astimezone().isoformat(),
        },
    )
    if not ok:
        line_push.send_admin_alert(
            "result_delivery_failed",
            session.get("display_name", ""),
            user_id,
            "PASS message could not be delivered",
        )


def _deliver_fail(session_token: str, user_id: str, result: dict) -> None:
    from phase2.config_phase2 import MAX_ATTEMPTS
    session = session_store.get_session(session_token) or {}
    attempts = session.get("attempts", 1)
    remaining = max(0, MAX_ATTEMPTS - attempts)

    if result.get("fail_reason") == "hard_gate":
        ok = line_push.send_fail_hard_gate(user_id, RETAKE_COOLDOWN_DAYS)
    else:
        ok = line_push.send_fail_below_threshold(user_id, RETAKE_COOLDOWN_DAYS, remaining)

    session_store.update_session(
        session_token,
        {
            "status": "failed" if ok else "result_delivery_failed",
            "result_delivered_at": datetime.now(timezone.utc).astimezone().isoformat(),
        },
    )
    if not ok:
        line_push.send_admin_alert(
            "result_delivery_failed",
            session.get("display_name", ""),
            user_id,
            "FAIL message could not be delivered",
        )
