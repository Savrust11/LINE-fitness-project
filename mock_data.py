"""
mock_data.py - Static mock weight data for testing without a real device.

Usage:
    python main.py --mock         Start scheduler with mock data
    python main.py --mock --once  Single mock check (great for CI / first run)

The mock data simulates what WithingsAPI.get_latest_weight() would return,
so the rest of the pipeline (state check, LINE post) runs exactly as in
production.
"""

import time
from datetime import datetime
from typing import Optional

# ── Static measurement history (most recent first) ────────────────────────────
# Mirrors the real Withings API return format.
_MOCK_MEASUREMENTS: list[dict] = [
    {"weight": 72.4, "time": "2026-05-06 08:30", "name": "田中 太郎"},
    {"weight": 72.1, "time": "2026-05-05 07:45", "name": "田中 太郎"},
    {"weight": 72.6, "time": "2026-05-04 08:15", "name": "田中 太郎"},
    {"weight": 73.0, "time": "2026-05-03 09:00", "name": "田中 太郎"},
    {"weight": 72.8, "time": "2026-05-02 07:30", "name": "田中 太郎"},
]


def get_mock_latest_weight() -> Optional[dict]:
    """
    Return the most recent mock weight measurement.

    Returns:
        dict → {"weight": float (kg), "timestamp": int (Unix)}

    This function has the same signature as WithingsAPI.get_latest_weight()
    so it can be used as a drop-in replacement during testing.
    """
    latest = _MOCK_MEASUREMENTS[0]
    dt = datetime.strptime(latest["time"], "%Y-%m-%d %H:%M")
    return {
        "weight":    latest["weight"],
        "timestamp": int(dt.timestamp()),
        "name":      latest.get("name", "ユーザー"),
    }


def get_mock_fresh_measurement() -> dict:
    """
    Simulate a brand-new measurement taken at the current time.

    Useful for end-to-end testing of the full pipeline when you want the
    duplicate-prevention check to always pass (new timestamp each run).
    """
    return {
        "weight":    72.4,
        "timestamp": int(time.time()),
        "name":      "田中 太郎",
    }
