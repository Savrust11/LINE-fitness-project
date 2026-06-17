"""
webhook_server.py - Flask app: LINE① webhook + aptitude test web app + CloudSign webhook.

Endpoints:
  POST /webhook             — LINE Messaging API webhook (LINE①)
  POST /contract/webhook    — CloudSign completion webhook
  GET  /health              — health probe
  GET  /test/<token>        — aptitude test form (registered via blueprint)
"""

import base64
import hashlib
import hmac
import json
import logging
import os
import threading
from datetime import datetime, timezone, timedelta

from flask import Flask, request, abort, jsonify

from phase2.config_phase2 import (
    LINE_CHANNEL_SECRET_SCREENING,
    PUBLIC_HOST,
    PROCESSED_EVENTS_FILE,
    RETAKE_COOLDOWN_DAYS,
    ensure_storage_dir,
)
from phase2 import session_store, line_push, retake_policy, contract_service
from phase2.web_app import test_app

logger = logging.getLogger(__name__)

app = Flask(__name__)
app.register_blueprint(test_app)

_events_lock = threading.Lock()


# ── Helpers ────────────────────────────────────────────────────────────────

def _verify_line_signature(body: bytes, signature: str | None) -> bool:
    if not signature or not LINE_CHANNEL_SECRET_SCREENING:
        return False
    mac = hmac.new(
        LINE_CHANNEL_SECRET_SCREENING.encode("utf-8"),
        body,
        hashlib.sha256,
    ).digest()
    expected = base64.b64encode(mac).decode("utf-8")
    return hmac.compare_digest(expected, signature)


def _build_test_url(session_token: str) -> str:
    return f"{PUBLIC_HOST.rstrip('/')}/test/{session_token}"


def _load_processed_events() -> set[str]:
    if not os.path.exists(PROCESSED_EVENTS_FILE):
        return set()
    try:
        with open(PROCESSED_EVENTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return set(data.get("event_ids", []))
    except (OSError, json.JSONDecodeError):
        return set()


def _save_processed_event(event_id: str) -> None:
    ensure_storage_dir()
    with _events_lock:
        events = _load_processed_events()
        events.add(event_id)
        # keep the most recent ~1000
        events_list = list(events)[-1000:]
        with open(PROCESSED_EVENTS_FILE, "w", encoding="utf-8") as f:
            json.dump({"event_ids": events_list}, f)


# ── Routes ─────────────────────────────────────────────────────────────────

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "phase": 2}), 200


@app.route("/webhook", methods=["POST"])
def line_webhook():
    body = request.get_data()
    signature = request.headers.get("X-Line-Signature")
    if not _verify_line_signature(body, signature):
        logger.warning("Invalid LINE signature")
        abort(403)

    try:
        payload = json.loads(body.decode("utf-8"))
    except json.JSONDecodeError:
        abort(400)

    processed = _load_processed_events()
    for event in payload.get("events", []):
        event_id = event.get("webhookEventId") or f"{event.get('type')}_{event.get('timestamp')}"
        if event_id in processed:
            continue
        try:
            _route_event(event)
        except Exception:
            logger.exception("Error handling event %s", event_id)
        finally:
            _save_processed_event(event_id)

    return "OK", 200


def _route_event(event: dict) -> None:
    etype = event.get("type")
    source = event.get("source") or {}
    user_id = source.get("userId")
    reply_token = event.get("replyToken")

    if etype == "follow" and user_id:
        _handle_follow(user_id, reply_token)
    elif etype == "message" and user_id:
        _handle_message(user_id, reply_token)
    elif etype == "unfollow" and user_id:
        _handle_unfollow(user_id)


def _handle_follow(user_id: str, reply_token: str | None) -> None:
    decision = retake_policy.evaluate(user_id)
    if not decision.allowed:
        _send_blocked(user_id, decision)
        return
    session = session_store.create_session(user_id)
    test_url = _build_test_url(session["session_token"])
    line_push.send_welcome(user_id, test_url)


def _handle_message(user_id: str, reply_token: str | None) -> None:
    sessions = session_store.list_sessions_by_user(user_id)
    in_progress = [
        s for s in sessions
        if s.get("status") in ("registered", "submitted")
    ]
    if in_progress:
        latest = max(in_progress, key=lambda s: s.get("created_at", ""))
        test_url = _build_test_url(latest["session_token"])
        if reply_token:
            from phase2 import messages
            line_push.reply_text(reply_token, messages.text_received_guidance(test_url))
        return

    decision = retake_policy.evaluate(user_id)
    if not decision.allowed:
        _send_blocked(user_id, decision)
        return

    session = session_store.create_session(user_id)
    test_url = _build_test_url(session["session_token"])
    line_push.send_welcome(user_id, test_url)


def _handle_unfollow(user_id: str) -> None:
    sessions = session_store.list_sessions_by_user(user_id)
    for s in sessions:
        if s.get("status") in ("registered", "submitted"):
            session_store.update_session(s["session_token"], {"status": "withdrawn"})


def _send_blocked(user_id: str, decision) -> None:
    if decision.reason == "cooldown" and decision.next_retake_date:
        line_push.send_retake_blocked_cooldown(user_id, decision.next_retake_date)
    elif decision.reason == "max_attempts":
        line_push.send_retake_blocked_max(user_id)
    elif decision.reason == "in_progress":
        sessions = session_store.list_sessions_by_user(user_id)
        in_progress = [s for s in sessions if s.get("status") == "registered"]
        if in_progress:
            latest = max(in_progress, key=lambda s: s.get("created_at", ""))
            line_push.send_welcome(user_id, _build_test_url(latest["session_token"]))
    elif decision.reason == "already_passed":
        from phase2 import messages
        line_push.push_text(user_id, "すでに審査を通過されています。")


# ── CloudSign webhook ──────────────────────────────────────────────────────

@app.route("/contract/webhook", methods=["POST"])
def contract_webhook():
    body = request.get_data()
    signature = request.headers.get("X-CloudSign-Signature")
    if not contract_service.verify_webhook_signature(signature, body):
        abort(403)

    try:
        payload = json.loads(body.decode("utf-8"))
    except json.JSONDecodeError:
        abort(400)

    event = payload.get("event") or payload.get("type")
    external_id = payload.get("external_id") or payload.get("document", {}).get("external_id")
    if not external_id:
        return "OK", 200

    sessions = session_store.list_sessions_by_user(external_id)
    if not sessions:
        return "OK", 200
    target = max(sessions, key=lambda s: s.get("created_at", ""))
    token = target["session_token"]

    if event in ("document.signed", "signed"):
        session_store.update_session(
            token,
            {
                "status": "contract_signed",
                "signed_at": datetime.now(timezone.utc).astimezone().isoformat(),
            },
        )
        # Phase 3 hook: payment URL
        payment_url = payload.get("payment_url", "https://example.com/payment-coming-soon")
        line_push.send_payment_url(external_id, payment_url)

    elif event in ("document.declined", "declined"):
        session_store.update_session(token, {"status": "contract_declined"})
        line_push.send_admin_alert(
            "contract_declined",
            target.get("display_name", ""),
            external_id,
            "Applicant declined the contract",
        )

    return "OK", 200


# ── Entrypoint ─────────────────────────────────────────────────────────────

def create_app() -> Flask:
    return app


if __name__ == "__main__":
    from phase2.config_phase2 import WEBHOOK_PORT
    # Start the scheduler eagerly so persisted jobs resume on boot
    from phase2 import result_scheduler
    result_scheduler.get_scheduler()
    logging.basicConfig(level=logging.INFO)
    app.run(host="0.0.0.0", port=WEBHOOK_PORT, debug=False)
