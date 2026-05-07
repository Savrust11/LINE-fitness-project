"""
main.py - Entry point for the Withings → LINE Weight Update System (Phase 1).

Commands
--------
  python main.py --setup        Run one-time Withings OAuth2 authorization
  python main.py                Start the scheduler (polls every 5 min by default)
  python main.py --once         Single check then exit (perfect for cron)
  python main.py --mock         Scheduler with mock data (no real API keys needed)
  python main.py --mock --once  Single mock check — best for first-time testing

System flow
-----------
  Withings scale → Withings cloud → poll API → duplicate check → LINE group
"""

import argparse
import logging
import sys

from config import MOCK_MODE, validate_config
from withings_api import WithingsAPI
from line_bot import LineBotClient
from mock_data import get_mock_latest_weight
from scheduler import create_scheduler
from state import StateManager

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  [%(levelname)-8s]  %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


# ── Core job ──────────────────────────────────────────────────────────────────

def check_and_post_weight(
    withings: WithingsAPI,
    line_client: LineBotClient,
    state: StateManager,
    mock_mode: bool = False,
) -> None:
    """
    Fetch the latest weight measurement and post it to LINE — but only when
    the measurement is new (not already posted).

    This function is called by the scheduler on every poll interval.
    All exceptions are caught so a transient error never stops the scheduler.
    """
    try:
        # ── 1. Fetch measurement ───────────────────────────────────────────
        if mock_mode:
            logger.info("[MOCK] Using mock weight data.")
            measurement = get_mock_latest_weight()
        else:
            logger.info("Fetching latest weight from Withings API…")
            measurement = withings.get_latest_weight()

        if not measurement:
            logger.info("No measurement data available — skipping this poll.")
            return

        weight    = measurement["weight"]
        timestamp = measurement["timestamp"]

        # ── 2. Duplicate check ─────────────────────────────────────────────
        if state.is_already_sent(timestamp):
            logger.info(
                "Measurement (ts=%s, %.1f kg) already posted — skipping.",
                timestamp, weight,
            )
            return

        # ── 3. Post to LINE ────────────────────────────────────────────────
        logger.info("New measurement: %.1f kg (ts=%s) — posting to LINE…", weight, timestamp)
        success = line_client.send_weight_update(weight, timestamp)

        if success:
            state.mark_as_sent(timestamp)
            logger.info("Successfully posted to LINE and state updated.")
        else:
            logger.error("LINE post failed — will retry on next poll.")

    except Exception as exc:  # noqa: BLE001
        logger.error("Unexpected error in job: %s", exc, exc_info=True)


# ── One-time OAuth2 setup ─────────────────────────────────────────────────────

def run_setup(withings: WithingsAPI) -> None:
    """Interactive first-time Withings OAuth2 authorization."""
    print("\n" + "=" * 52)
    print("   Withings OAuth2 Setup")
    print("=" * 52)

    if withings.is_authorized():
        print("\nExisting tokens found in tokens.json.")
        choice = input("Re-authorize? (y/N): ").strip().lower()
        if choice != "y":
            print("Setup skipped — existing tokens retained.\n")
            return

    withings.authorize()

    print("\n✓  Setup complete!")
    print("   Run the scheduler :  python main.py")
    print("   Test with mock    :  python main.py --mock --once\n")


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Withings → LINE Weight Update System — Phase 1",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--setup",
        action="store_true",
        help="Run one-time Withings OAuth2 authorization.",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Use mock data instead of the real Withings API.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single weight check then exit (suitable for cron).",
    )
    parser.add_argument(
        "--reset-state",
        action="store_true",
        help="Clear the last-sent state so the next measurement is always posted.",
    )
    args = parser.parse_args()

    use_mock = args.mock or MOCK_MODE

    # ── --reset-state (no config or API needed) ────────────────────────────
    if args.reset_state:
        StateManager().reset()
        logger.info("State reset complete.")
        return

    if use_mock:
        logger.info("MOCK MODE — no real API calls will be made.")

    # ── Validate config ────────────────────────────────────────────────────
    if not validate_config(mock_mode=use_mock):
        sys.exit(1)

    # ── Instantiate clients ────────────────────────────────────────────────
    withings    = WithingsAPI()
    line_client = LineBotClient()
    state       = StateManager()

    # ── --setup ────────────────────────────────────────────────────────────
    if args.setup:
        run_setup(withings)
        return

    # ── Guard: must be authorized before going live ────────────────────────
    if not use_mock and not withings.is_authorized():
        print("\nNot yet authorized with Withings.")
        print("Run:  python main.py --setup\n")
        sys.exit(1)

    # ── Define job closure ─────────────────────────────────────────────────
    def job() -> None:
        check_and_post_weight(withings, line_client, state, mock_mode=use_mock)

    # ── --once: single check ───────────────────────────────────────────────
    if args.once:
        logger.info("Running single weight check…")
        job()
        logger.info("Done.")
        return

    # ── Continuous scheduler ───────────────────────────────────────────────
    logger.info("Starting Withings polling scheduler…")
    job()  # Immediate check on startup so we don't wait for the first interval

    scheduler = create_scheduler(job)
    try:
        scheduler.start()          # Blocks until KeyboardInterrupt
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped. Goodbye.")


if __name__ == "__main__":
    main()
