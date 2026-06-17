"""
session_store.py - NDJSON-based session persistence.

Each line in storage/sessions.ndjson is a JSON object representing a session.
For multi-process safety, replace with SQLite in production.
"""

import json
import os
import secrets
import threading
from datetime import datetime, timezone, timedelta
from typing import Any

from phase2.config_phase2 import (
    SESSIONS_FILE,
    SESSION_EXPIRY_DAYS,
    ensure_storage_dir,
)

_lock = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def generate_token() -> str:
    return secrets.token_urlsafe(32)


def create_session(line1_user_id: str, display_name: str = "") -> dict[str, Any]:
    """Create a new session record and append it to sessions.ndjson."""
    ensure_storage_dir()
    session = {
        "session_token": generate_token(),
        "line1_user_id": line1_user_id,
        "display_name": display_name,
        "created_at": _now_iso(),
        "status": "registered",
        "answers": None,
        "submitted_at": None,
        "result": None,
        "result_delivered_at": None,
        "contract_document_id": None,
        "contract_url": None,
        "signed_at": None,
        "email": None,
        "attempts": _count_attempts(line1_user_id) + 1,
    }
    _append(session)
    return session


def get_session(session_token: str) -> dict[str, Any] | None:
    """Return the latest version of the session with the given token."""
    latest: dict[str, Any] | None = None
    for rec in _read_all():
        if rec.get("session_token") == session_token:
            latest = rec
    return latest


def list_sessions_by_user(line1_user_id: str) -> list[dict[str, Any]]:
    """Return all session records (latest version per token) for a user."""
    by_token: dict[str, dict[str, Any]] = {}
    for rec in _read_all():
        if rec.get("line1_user_id") == line1_user_id:
            by_token[rec["session_token"]] = rec
    return list(by_token.values())


def update_session(session_token: str, patch: dict[str, Any]) -> dict[str, Any]:
    """Append an updated record (current + patch applied)."""
    current = get_session(session_token)
    if current is None:
        raise KeyError(f"Session not found: {session_token}")
    updated = {**current, **patch, "updated_at": _now_iso()}
    _append(updated)
    return updated


def is_expired(session: dict[str, Any]) -> bool:
    created = datetime.fromisoformat(session["created_at"])
    age = datetime.now(created.tzinfo) - created
    return age > timedelta(days=SESSION_EXPIRY_DAYS)


def _count_attempts(line1_user_id: str) -> int:
    """Count how many sessions exist for this user (used for `attempts` field)."""
    seen_tokens: set[str] = set()
    for rec in _read_all():
        if rec.get("line1_user_id") == line1_user_id:
            seen_tokens.add(rec["session_token"])
    return len(seen_tokens)


def _append(record: dict[str, Any]) -> None:
    ensure_storage_dir()
    with _lock:
        with open(SESSIONS_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _read_all() -> list[dict[str, Any]]:
    if not os.path.exists(SESSIONS_FILE):
        return []
    records: list[dict[str, Any]] = []
    with _lock:
        with open(SESSIONS_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return records
