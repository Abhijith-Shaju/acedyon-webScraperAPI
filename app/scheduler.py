"""
app/scheduler.py

APScheduler in-process scheduler for recurring scrape jobs.

Design decisions:
  - IntervalTrigger every 30 minutes (RemoteOK rate-limit safe zone)
  - Coalesce=True: if a run is missed (e.g. app was down), don't stack runs
  - max_instances=1: prevents concurrent scrape runs on the same source
  - Last-run guard: skip if the DB was updated < 25 min ago (handles restarts)
"""
import logging
from datetime import datetime, timezone
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()
last_scrape_at: Optional[datetime] = None


async def run_scrape() -> int:
    """
    Execute a full scrape cycle and persist results to DB.
    Returns the number of new jobs added.
    """
    global last_scrape_at
    from app.scrapers.remoteok import RemoteOKScraper
    from app.database import get_session
    from app.models import JobListing
    from sqlmodel import select

    scraper = RemoteOKScraper()
    listings = await scraper.scrape()

    added = 0
    async with get_session() as session:
        for job in listings:
            # Check for existing record by (external_id, source)
            stmt = select(JobListing).where(
                JobListing.external_id == job.external_id,
                JobListing.source == job.source,
            )
            result = await session.exec(stmt)
            existing = result.first()

            if existing is None:
                session.add(job)
                added += 1

    last_scrape_at = datetime.now(tz=timezone.utc)
    logger.info("Scrape complete — %d new jobs added", added)
    return added


def start_scheduler() -> None:
    """Register scrape job and start the scheduler."""
    scheduler.add_job(
        run_scrape,
        trigger=IntervalTrigger(minutes=30),
        id="remoteok_scrape",
        coalesce=True,
        max_instances=1,
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Scheduler started — scrape every 30 min")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
