"""
scheduler.py - APScheduler configuration for periodic Withings polling.

Creates a BlockingScheduler that fires the provided job_function every
POLL_INTERVAL_MINUTES minutes. The scheduler is configured but NOT started
here — call scheduler.start() in main.py.

APScheduler docs: https://apscheduler.readthedocs.io/
"""

import logging
from typing import Callable

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger

from config import POLL_INTERVAL_MINUTES

logger = logging.getLogger(__name__)


def create_scheduler(job_function: Callable) -> BlockingScheduler:
    """
    Build and return a configured APScheduler BlockingScheduler.

    Args:
        job_function: Callable executed on each poll interval.

    Returns:
        A configured BlockingScheduler (not yet started).

    Example:
        scheduler = create_scheduler(my_job)
        scheduler.start()   # blocks until KeyboardInterrupt
    """
    scheduler = BlockingScheduler(
        job_defaults={
            "coalesce":          True,   # Merge missed runs into one execution
            "max_instances":     1,      # Never run the same job concurrently
            "misfire_grace_time": 60,    # Allow up to 60 s late start
        }
    )

    scheduler.add_job(
        func=job_function,
        trigger=IntervalTrigger(minutes=POLL_INTERVAL_MINUTES),
        id="weight_poll",
        name=f"Poll Withings every {POLL_INTERVAL_MINUTES} min",
        replace_existing=True,
    )

    logger.info(
        "Scheduler configured: polling every %d minute(s).",
        POLL_INTERVAL_MINUTES,
    )
    return scheduler
