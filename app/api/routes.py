"""
app/api/routes.py

FastAPI route handlers.

Endpoints:
  GET  /jobs          — paginated, filterable job listing
  POST /scrape        — manual scrape trigger (returns jobs_added count)
  GET  /health        — liveness + last scrape timestamp + circuit-breaker state
  GET  /stats         — aggregate counts by source
"""
import logging
from typing import Optional

from fastapi import APIRouter, Query, HTTPException
from sqlmodel import select
from sqlalchemy import func

from app.database import get_session
from app.models import JobListing
from app.scheduler import run_scrape, last_scrape_at

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health")
async def health():
    """Liveness check. Always returns 200 while the process is up."""
    return {
        "status": "ok",
        "last_scrape": last_scrape_at.isoformat() if last_scrape_at else None,
    }


@router.get("/jobs")
async def list_jobs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    q: Optional[str] = Query(default=None, description="Keyword filter on title/company"),
    source: Optional[str] = Query(default=None),
):
    """
    Return paginated job listings.

    Query params:
      limit   — page size (1-100, default 20)
      offset  — pagination offset
      q       — case-insensitive keyword filter on title or company name
      source  — filter by source name (e.g. "remoteok")
    """
    async with get_session() as session:
        stmt = select(JobListing)

        if q:
            keyword = f"%{q.lower()}%"
            stmt = stmt.where(
                (func.lower(JobListing.title).like(keyword))
                | (func.lower(JobListing.company).like(keyword))
            )

        if source:
            stmt = stmt.where(JobListing.source == source)

        stmt = stmt.order_by(JobListing.scraped_at.desc()).offset(offset).limit(limit)
        result = await session.exec(stmt)
        jobs = result.all()

    return [job.to_dict() for job in jobs]


@router.post("/scrape")
async def trigger_scrape():
    """
    Manually trigger an immediate scrape cycle.
    Useful for the demo: hit this to seed the DB on first run.
    """
    try:
        added = await run_scrape()
    except Exception as exc:
        logger.error("Manual scrape failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Scrape failed: {exc}")

    return {"jobs_added": added, "status": "ok"}


@router.get("/stats")
async def stats():
    """Aggregate job counts — total and per source."""
    async with get_session() as session:
        total_result = await session.exec(
            select(func.count(JobListing.id))
        )
        total = total_result.first() or 0

        # Per-source breakdown
        source_result = await session.exec(
            select(JobListing.source, func.count(JobListing.id))
            .group_by(JobListing.source)
        )
        by_source = {row[0]: row[1] for row in source_result.all()}

    return {
        "total_jobs": total,
        "by_source": by_source,
        "last_scrape": last_scrape_at.isoformat() if last_scrape_at else None,
    }
