"""
withings_api.py - Withings API client.

Handles the full OAuth2 lifecycle (authorization, token exchange, token refresh)
and fetches weight measurements from the Withings cloud.

Withings API reference: https://developer.withings.com/api-reference/
"""

import json
import time
import logging
import webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlencode, urlparse, parse_qs
from typing import Optional

import requests

from config import (
    WITHINGS_CLIENT_ID,
    WITHINGS_CLIENT_SECRET,
    WITHINGS_REDIRECT_URI,
    TOKEN_FILE,
)

logger = logging.getLogger(__name__)

# ── Withings API Endpoints ────────────────────────────────────────────────────
_AUTH_URL    = "https://account.withings.com/oauth2_user/authorize2"
_TOKEN_URL   = "https://wbs.api.withings.net/v2/oauth2"
_MEASURE_URL = "https://wbsapi.withings.net/measure"

# Withings meastype=1 → weight in kilograms
_MEASTYPE_WEIGHT = 1


# ── OAuth2 Callback Handler ───────────────────────────────────────────────────

class _CallbackHandler(BaseHTTPRequestHandler):
    """
    Minimal HTTP request handler that captures the OAuth2 authorization code
    from the Withings redirect URI (http://localhost:<port>/callback).
    """

    auth_code: Optional[str] = None

    def do_GET(self) -> None:
        params = parse_qs(urlparse(self.path).query)
        if "code" in params:
            _CallbackHandler.auth_code = params["code"][0]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(
                b"<h1>Authorization successful!</h1>"
                b"<p>You may close this window and return to the terminal.</p>"
            )
        else:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(
                b"<h1>Authorization failed.</h1>"
                b"<p>No authorization code was received.</p>"
            )

    def log_message(self, format, *args) -> None:  # noqa: A002
        """Suppress default HTTPServer access log output."""
        pass


# ── Withings API Client ───────────────────────────────────────────────────────

class WithingsAPI:
    """
    Withings API client.

    Typical usage:
        api = WithingsAPI()
        if not api.is_authorized():
            api.authorize()          # one-time interactive OAuth2 setup

        measurement = api.get_latest_weight()
        # → {"weight": 72.4, "timestamp": 1746518400}
    """

    def __init__(self) -> None:
        self._tokens: dict = self._load_tokens()

    # ── Token persistence ─────────────────────────────────────────────────────

    def _load_tokens(self) -> dict:
        """Load stored OAuth2 tokens from TOKEN_FILE. Returns {} if not found."""
        try:
            with open(TOKEN_FILE, "r") as f:
                return json.load(f)
        except FileNotFoundError:
            return {}
        except json.JSONDecodeError:
            logger.warning("Token file is corrupted — re-authorization required.")
            return {}

    def _save_tokens(self, tokens: dict) -> None:
        """Persist OAuth2 tokens to TOKEN_FILE."""
        self._tokens = tokens
        with open(TOKEN_FILE, "w") as f:
            json.dump(tokens, f, indent=2)
        logger.debug("Tokens saved → %s", TOKEN_FILE)

    def is_authorized(self) -> bool:
        """Return True if a stored access token exists."""
        return bool(self._tokens.get("access_token"))

    # ── OAuth2 authorization flow ─────────────────────────────────────────────

    def authorize(self) -> None:
        """
        Run the interactive OAuth2 authorization flow.

        1. Opens the Withings consent page in the user's browser.
        2. Starts a temporary local HTTP server to catch the redirect.
        3. Exchanges the authorization code for access + refresh tokens.
        4. Saves tokens to TOKEN_FILE for future use.
        """
        params = {
            "response_type": "code",
            "client_id":     WITHINGS_CLIENT_ID,
            "redirect_uri":  WITHINGS_REDIRECT_URI,
            "scope":         "user.metrics",
            "state":         "withings_scale_phase1",
        }
        auth_url = f"{_AUTH_URL}?{urlencode(params)}"

        print("\nOpening Withings authorization page in your browser…")
        print(f"If the browser does not open, visit this URL manually:\n\n  {auth_url}\n")
        webbrowser.open(auth_url)

        # Start a local server to receive the redirect
        port = urlparse(WITHINGS_REDIRECT_URI).port or 8080
        server = HTTPServer(("localhost", port), _CallbackHandler)
        server.timeout = 120  # 2 minutes for the user to approve

        print(f"Waiting for Withings to redirect to localhost:{port}…")
        server.handle_request()

        code = _CallbackHandler.auth_code
        if not code:
            raise RuntimeError(
                "Authorization failed: no code received within the 2-minute timeout."
            )

        self._exchange_code(code)

    def _exchange_code(self, code: str) -> None:
        """Exchange an authorization code for access + refresh tokens."""
        data = {
            "action":        "requesttoken",
            "grant_type":    "authorization_code",
            "client_id":     WITHINGS_CLIENT_ID,
            "client_secret": WITHINGS_CLIENT_SECRET,
            "code":          code,
            "redirect_uri":  WITHINGS_REDIRECT_URI,
        }
        resp = requests.post(_TOKEN_URL, data=data, timeout=30)
        resp.raise_for_status()

        body = self._parse_response(resp.json(), context="Token exchange")
        self._save_tokens(
            {
                "access_token":  body["access_token"],
                "refresh_token": body["refresh_token"],
                "expires_at":    int(time.time()) + body["expires_in"],
                "userid":        body.get("userid", ""),
            }
        )
        logger.info("OAuth2 authorization complete. Tokens stored in %s.", TOKEN_FILE)

    # ── Token refresh ─────────────────────────────────────────────────────────

    def _refresh_access_token(self) -> None:
        """Use the stored refresh token to obtain a new access token."""
        refresh_token = self._tokens.get("refresh_token")
        if not refresh_token:
            raise RuntimeError(
                "No refresh token available. Re-run: python main.py --setup"
            )

        data = {
            "action":        "refreshtoken",
            "grant_type":    "refresh_token",
            "client_id":     WITHINGS_CLIENT_ID,
            "client_secret": WITHINGS_CLIENT_SECRET,
            "refresh_token": refresh_token,
        }
        resp = requests.post(_TOKEN_URL, data=data, timeout=30)
        resp.raise_for_status()

        body = self._parse_response(resp.json(), context="Token refresh")
        self._save_tokens(
            {
                **self._tokens,
                "access_token":  body["access_token"],
                "refresh_token": body["refresh_token"],
                "expires_at":    int(time.time()) + body["expires_in"],
            }
        )
        logger.info("Access token refreshed successfully.")

    def _get_access_token(self) -> str:
        """
        Return a valid access token, refreshing it automatically if it has
        expired or is within 60 seconds of expiry.
        """
        expires_at = self._tokens.get("expires_at", 0)
        if int(time.time()) >= expires_at - 60:
            logger.info("Access token expired or expiring soon — refreshing…")
            self._refresh_access_token()
        return self._tokens["access_token"]

    # ── Measurements ──────────────────────────────────────────────────────────

    def get_latest_weight(self) -> Optional[dict]:
        """
        Fetch the most recent weight measurement from Withings API.

        Returns:
            dict  → {"weight": float (kg), "timestamp": int (Unix)}
            None  → if no measurements exist or an error occurred.
        """
        access_token = self._get_access_token()

        params = {
            "action":   "getmeas",
            "meastype": _MEASTYPE_WEIGHT,
            "category": 1,   # 1 = real measurements (not objectives)
            "limit":    1,   # Only the most recent
        }
        headers = {"Authorization": f"Bearer {access_token}"}

        try:
            resp = requests.get(
                _MEASURE_URL, params=params, headers=headers, timeout=30
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            logger.error("Network error while fetching measurements: %s", exc)
            return None

        result = resp.json()
        if result.get("status") != 0:
            logger.error(
                "Withings measure API returned error status %s: %s",
                result.get("status"),
                result,
            )
            return None

        groups = result.get("body", {}).get("measuregrps", [])
        if not groups:
            logger.info("No weight measurements found in Withings account.")
            return None

        # Parse the first (most recent) measure group
        latest = groups[0]
        for measure in latest.get("measures", []):
            if measure["type"] == _MEASTYPE_WEIGHT:
                # Withings stores: actual_value = measure["value"] * 10^measure["unit"]
                weight_kg = measure["value"] * (10 ** measure["unit"])
                return {
                    "weight":    round(weight_kg, 1),
                    "timestamp": latest["date"],
                }

        logger.warning("Weight type not found in latest measure group: %s", latest)
        return None

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _parse_response(result: dict, context: str) -> dict:
        """Validate a Withings API response envelope. Raises on non-zero status."""
        if result.get("status") != 0:
            raise RuntimeError(
                f"{context} failed — Withings status {result.get('status')}: {result}"
            )
        return result["body"]
