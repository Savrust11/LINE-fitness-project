"""
state.py - Lightweight persistence for duplicate-message prevention.

Tracks the Unix timestamp of the last measurement that was successfully
posted to LINE. Any measurement with a timestamp ≤ that value is skipped.

State is stored in STATE_FILE (default: state.json).
"""

import json
import logging
from typing import Optional

from config import STATE_FILE

logger = logging.getLogger(__name__)


class StateManager:
    """
    Manages a simple JSON file that records the last successfully sent
    measurement timestamp.

    Usage:
        state = StateManager()
        if not state.is_already_sent(ts):
            # … send message …
            state.mark_as_sent(ts)
    """

    def __init__(self) -> None:
        self._data: dict = self._load()

    # ── Persistence ───────────────────────────────────────────────────────────

    def _load(self) -> dict:
        """Load state from STATE_FILE. Returns {} if the file does not exist."""
        try:
            with open(STATE_FILE, "r") as f:
                return json.load(f)
        except FileNotFoundError:
            return {}
        except json.JSONDecodeError:
            logger.warning("State file is corrupted — resetting to empty state.")
            return {}

    def _save(self) -> None:
        """Write current in-memory state to STATE_FILE."""
        with open(STATE_FILE, "w") as f:
            json.dump(self._data, f, indent=2)

    # ── Public interface ──────────────────────────────────────────────────────

    def is_already_sent(self, timestamp: int) -> bool:
        """
        Return True if a measurement with this timestamp (or an earlier one)
        has already been posted to LINE.
        """
        last = self._data.get("last_sent_timestamp")
        return last is not None and last >= timestamp

    def mark_as_sent(self, timestamp: int) -> None:
        """Record that the measurement at `timestamp` was successfully sent."""
        self._data["last_sent_timestamp"] = timestamp
        self._save()
        logger.debug("State updated: last_sent_timestamp = %s", timestamp)

    def get_last_sent_timestamp(self) -> Optional[int]:
        """Return the last successfully sent timestamp, or None if never sent."""
        return self._data.get("last_sent_timestamp")

    def reset(self) -> None:
        """Clear state (useful for testing / re-sending last measurement)."""
        self._data = {}
        self._save()
        logger.info("State reset — next poll will post regardless of timestamp.")
