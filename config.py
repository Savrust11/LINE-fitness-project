"""
config.py - Centralized configuration management.

Loads all settings from environment variables (.env file).
All other modules import from here — never use os.getenv() directly elsewhere.
"""

import os
import logging
from dotenv import load_dotenv

# Load .env into the process environment before reading any value
load_dotenv()

logger = logging.getLogger(__name__)

# ── Withings OAuth2 ───────────────────────────────────────────────────────────
WITHINGS_CLIENT_ID: str = os.getenv("WITHINGS_CLIENT_ID", "")
WITHINGS_CLIENT_SECRET: str = os.getenv("WITHINGS_CLIENT_SECRET", "")
WITHINGS_REDIRECT_URI: str = os.getenv(
    "WITHINGS_REDIRECT_URI", "http://localhost:8080/callback"
)

# ── LINE Messaging API ────────────────────────────────────────────────────────
LINE_CHANNEL_ACCESS_TOKEN: str = os.getenv("LINE_CHANNEL_ACCESS_TOKEN", "")
LINE_GROUP_ID: str = os.getenv("LINE_GROUP_ID", "")

# ── App Settings ──────────────────────────────────────────────────────────────
# Set MOCK_MODE=true in .env to run without a real device or API keys
MOCK_MODE: bool = os.getenv("MOCK_MODE", "false").lower() == "true"

# How often the scheduler polls Withings (minutes)
POLL_INTERVAL_MINUTES: int = int(os.getenv("POLL_INTERVAL_MINUTES", "5"))

# Local file paths for lightweight persistence
TOKEN_FILE: str = os.getenv("TOKEN_FILE", "tokens.json")
STATE_FILE: str = os.getenv("STATE_FILE", "state.json")


def validate_config(mock_mode: bool = False) -> bool:
    """
    Validate that all required environment variables are present.

    In mock mode, Withings credentials are not required (no real API calls).
    Returns True if valid, False if any required value is missing.
    """
    errors: list[str] = []

    if not mock_mode:
        if not WITHINGS_CLIENT_ID:
            errors.append("WITHINGS_CLIENT_ID is not set.")
        if not WITHINGS_CLIENT_SECRET:
            errors.append("WITHINGS_CLIENT_SECRET is not set.")

    if not LINE_CHANNEL_ACCESS_TOKEN:
        errors.append("LINE_CHANNEL_ACCESS_TOKEN is not set.")
    if not LINE_GROUP_ID:
        errors.append("LINE_GROUP_ID is not set.")

    if errors:
        logger.error("Missing required configuration:")
        for msg in errors:
            logger.error("  ✗  %s", msg)
        logger.error("Please check your .env file — see .env.example for reference.")
        return False

    return True
