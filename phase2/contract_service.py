"""
contract_service.py - CloudSign API integration.

In MOCK_PHASE2 mode, returns a dummy contract URL without calling CloudSign.
Real CloudSign API endpoints/payloads may need adjustment once the client
provides actual API documentation and template IDs.
"""

import logging
import requests

from phase2.config_phase2 import (
    CLOUDSIGN_API_KEY,
    CONTRACT_TEMPLATE_ID,
    MOCK_PHASE2,
)

logger = logging.getLogger(__name__)

_BASE_URL = "https://api.cloudsign.jp/v1"


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {CLOUDSIGN_API_KEY}",
        "Content-Type": "application/json",
    }


def create_contract(user_id: str, display_name: str = "") -> dict[str, str]:
    """
    Create a CloudSign document from CONTRACT_TEMPLATE_ID for the given applicant.

    Returns:
        {"document_id": "...", "sign_url": "https://app.cloudsign.jp/sign/..."}
    """
    if MOCK_PHASE2 or not CLOUDSIGN_API_KEY:
        logger.info("[MOCK contract] user_id=%s name=%s", user_id, display_name)
        return {
            "document_id": f"mock_doc_{user_id[:8]}",
            "sign_url": f"https://example.com/mock-contract/{user_id}",
        }

    payload = {
        "template_id": CONTRACT_TEMPLATE_ID,
        "external_id": user_id,
        "metadata": {"line_display_name": display_name},
    }
    resp = requests.post(
        f"{_BASE_URL}/documents",
        json=payload,
        headers=_headers(),
        timeout=30,
    )
    resp.raise_for_status()
    doc = resp.json()
    document_id = doc.get("id")

    url_resp = requests.get(
        f"{_BASE_URL}/documents/{document_id}/sign_url",
        headers=_headers(),
        timeout=30,
    )
    url_resp.raise_for_status()
    sign_url = url_resp.json().get("sign_url")

    return {"document_id": document_id, "sign_url": sign_url}


def verify_webhook_signature(signature: str | None, body: bytes) -> bool:
    """Placeholder — implement per CloudSign's signing scheme once documented."""
    if MOCK_PHASE2:
        return True
    # TODO: implement HMAC verification once CloudSign signing scheme is confirmed
    return signature is not None
