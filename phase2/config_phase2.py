"""
config_phase2.py - Phase 2 configuration.

Loads Phase 2-specific environment variables. Phase 1 settings remain in config.py.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ── LINE① (Screening) ────────────────────────────────────────────────────────
LINE_CHANNEL_SECRET_SCREENING: str = os.getenv("LINE_CHANNEL_SECRET_SCREENING", "")
LINE_CHANNEL_ACCESS_TOKEN_SCREENING: str = os.getenv(
    "LINE_CHANNEL_ACCESS_TOKEN_SCREENING", ""
)

# ── Admin Notification ──────────────────────────────────────────────────────
ADMIN_LINE_USER_ID: str = os.getenv("ADMIN_LINE_USER_ID", "")

# ── Web App ─────────────────────────────────────────────────────────────────
WEBHOOK_PORT: int = int(os.getenv("WEBHOOK_PORT", "8000"))
PUBLIC_HOST: str = os.getenv("PUBLIC_HOST", "http://localhost:8000")
SESSION_EXPIRY_DAYS: int = int(os.getenv("SESSION_EXPIRY_DAYS", "7"))

# ── Result Delivery ─────────────────────────────────────────────────────────
RESULT_DELAY_MINUTES: int = int(os.getenv("RESULT_DELAY_MINUTES", "30"))

# ── Re-take Policy ──────────────────────────────────────────────────────────
RETAKE_COOLDOWN_DAYS: int = int(os.getenv("RETAKE_COOLDOWN_DAYS", "7"))
MAX_ATTEMPTS: int = int(os.getenv("MAX_ATTEMPTS", "2"))

# ── CloudSign ───────────────────────────────────────────────────────────────
CLOUDSIGN_API_KEY: str = os.getenv("CLOUDSIGN_API_KEY", "")
CONTRACT_TEMPLATE_ID: str = os.getenv("CONTRACT_TEMPLATE_ID", "")
CONTRACT_EXPIRY_REMINDER_DAYS: int = int(os.getenv("CONTRACT_EXPIRY_REMINDER_DAYS", "7"))

# ── Storage ─────────────────────────────────────────────────────────────────
STORAGE_DIR: str = os.getenv("STORAGE_DIR", "./storage")
SESSIONS_FILE: str = os.path.join(STORAGE_DIR, "sessions.ndjson")
JOBS_DB: str = os.path.join(STORAGE_DIR, "jobs.db")
PROCESSED_EVENTS_FILE: str = os.path.join(STORAGE_DIR, "processed_events.json")

# ── Dev / Mock Mode ─────────────────────────────────────────────────────────
MOCK_PHASE2: bool = os.getenv("MOCK_PHASE2", "false").lower() == "true"


def ensure_storage_dir() -> None:
    """Create the storage directory if it does not exist."""
    os.makedirs(STORAGE_DIR, exist_ok=True)
