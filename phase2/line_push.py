"""
line_push.py - LINE Messaging API push wrapper for Phase 2.

Uses the screening LINE official account (LINE①) credentials.
"""

import logging
import requests

from phase2.config_phase2 import (
    LINE_CHANNEL_ACCESS_TOKEN_SCREENING,
    ADMIN_LINE_USER_ID,
    MOCK_PHASE2,
)
from phase2 import messages

logger = logging.getLogger(__name__)

_PUSH_URL = "https://api.line.me/v2/bot/message/push"
_REPLY_URL = "https://api.line.me/v2/bot/message/reply"


def _headers() -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {LINE_CHANNEL_ACCESS_TOKEN_SCREENING}",
    }


def push_text(user_id: str, text: str) -> bool:
    """Send a text push message to a single user."""
    if MOCK_PHASE2:
        logger.info("[MOCK push] to=%s text=%s", user_id, text[:80])
        return True

    payload = {"to": user_id, "messages": [{"type": "text", "text": text}]}
    try:
        resp = requests.post(_PUSH_URL, json=payload, headers=_headers(), timeout=30)
    except requests.RequestException as exc:
        logger.error("LINE push network error: %s", exc)
        return False

    if resp.status_code == 200:
        return True
    logger.error("LINE push failed: HTTP %s — %s", resp.status_code, resp.text)
    return False


def reply_text(reply_token: str, text: str) -> bool:
    """Reply to a user event using a reply token."""
    if MOCK_PHASE2:
        logger.info("[MOCK reply] token=%s text=%s", reply_token, text[:80])
        return True

    payload = {
        "replyToken": reply_token,
        "messages": [{"type": "text", "text": text}],
    }
    try:
        resp = requests.post(_REPLY_URL, json=payload, headers=_headers(), timeout=30)
    except requests.RequestException as exc:
        logger.error("LINE reply network error: %s", exc)
        return False

    if resp.status_code == 200:
        return True
    logger.error("LINE reply failed: HTTP %s — %s", resp.status_code, resp.text)
    return False


def send_welcome(user_id: str, test_url: str) -> bool:
    return push_text(user_id, messages.welcome(test_url))


def send_pass_result(user_id: str, contract_url: str) -> bool:
    return push_text(user_id, messages.pass_result(contract_url))


def send_fail_below_threshold(user_id: str, cooldown_days: int, remaining_attempts: int) -> bool:
    return push_text(
        user_id,
        messages.fail_below_threshold(cooldown_days, remaining_attempts),
    )


def send_fail_hard_gate(user_id: str, cooldown_days: int) -> bool:
    return push_text(user_id, messages.fail_hard_gate(cooldown_days))


def send_retake_blocked_cooldown(user_id: str, next_retake_date: str) -> bool:
    return push_text(user_id, messages.retake_blocked_cooldown(next_retake_date))


def send_retake_blocked_max(user_id: str) -> bool:
    return push_text(user_id, messages.retake_blocked_max())


def send_payment_url(user_id: str, payment_url: str) -> bool:
    return push_text(user_id, messages.payment_url(payment_url))


def send_admin_alert(alert_type: str, display_name: str, user_id: str, detail: str) -> bool:
    if not ADMIN_LINE_USER_ID:
        logger.warning("ADMIN_LINE_USER_ID not set; skipping admin alert")
        return False
    return push_text(
        ADMIN_LINE_USER_ID,
        messages.admin_alert(alert_type, display_name, user_id, detail),
    )
