"""
line_bot.py - LINE Messaging API client.

Sends formatted weight update messages to a LINE group via push messaging.

LINE Messaging API reference: https://developers.line.biz/en/reference/messaging-api/
"""

import logging
from datetime import datetime
from typing import Optional

import requests

from config import LINE_CHANNEL_ACCESS_TOKEN, LINE_GROUP_ID

logger = logging.getLogger(__name__)

_LINE_PUSH_URL = "https://api.line.me/v2/bot/message/push"


class LineBotClient:
    """
    LINE Messaging API client.

    Sends push messages to a specific LINE group.

    Requires LINE_CHANNEL_ACCESS_TOKEN and LINE_GROUP_ID in the environment.
    """

    def __init__(self) -> None:
        self._headers = {
            "Content-Type":  "application/json",
            "Authorization": f"Bearer {LINE_CHANNEL_ACCESS_TOKEN}",
        }

    def send_weight_update(self, weight_kg: float, timestamp: int) -> bool:
        """
        Send a formatted weight update message to the LINE group.

        Args:
            weight_kg:  Weight in kilograms (e.g. 72.4).
            timestamp:  Unix timestamp of the measurement.

        Returns:
            True if the message was delivered, False otherwise.
        """
        message_text = self._format_message(weight_kg, timestamp)
        return self._push(message_text)

    # ── Message formatting ────────────────────────────────────────────────────

    def _format_message(self, weight_kg: float, timestamp: int) -> str:
        """Build the human-readable weight update string sent to LINE."""
        dt = datetime.fromtimestamp(timestamp)
        time_str = dt.strftime("%H:%M")              # e.g. 08:30
        date_str = dt.strftime("%Y年%m月%d日")       # e.g. 2026年05月06日

        return (
            "⚖️ 体重のアップデート\n"
            "━━━━━━━━━━━━━━━━\n"
            f"体重　：{weight_kg} kg\n"
            f"時刻　：{time_str}\n"
            f"日付　：{date_str}\n"
            "━━━━━━━━━━━━━━━━\n"
            "頑張ってください！💪"
        )

    # ── Push message ──────────────────────────────────────────────────────────

    def _push(self, text: str) -> bool:
        """Send a text push message to the configured LINE group ID."""
        payload = {
            "to": LINE_GROUP_ID,
            "messages": [{"type": "text", "text": text}],
        }

        try:
            resp = requests.post(
                _LINE_PUSH_URL,
                json=payload,
                headers=self._headers,
                timeout=30,
            )
        except requests.RequestException as exc:
            logger.error("Network error sending LINE message: %s", exc)
            return False

        if resp.status_code == 200:
            logger.info("LINE push message delivered successfully.")
            return True

        logger.error(
            "LINE API error: HTTP %s — %s",
            resp.status_code,
            resp.text,
        )
        return False
