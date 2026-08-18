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
from app.models import (
    JobListing,
    JobResponse,
    HealthResponse,
    ScrapeResponse,
    StatsResponse,
)
from app.scheduler import run_scrape, get_last_scrape_at

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health():
    """Liveness check. Always returns 200 while the process is up."""
    last_scrape = get_last_scrape_at()
    return {
        "status": "ok",
        "last_scrape": last_scrape.isoformat() if last_scrape else None,
    }


@router.get("/jobs", response_model=list[JobResponse])
async def list_jobs(
    limit: int = Query(default=20, ge=1, le=100, description="Page size (1-100)"),
    offset: int = Query(default=0, ge=0, description="Pagination offset"),
    q: Optional[str] = Query(default=None, description="Keyword filter on title or company"),
    tag: Optional[str] = Query(default=None, description="Tag/skill filter (e.g. 'python', 'react')"),
    source: Optional[str] = Query(default=None, description="Source filter (e.g. 'remoteok')"),
):
    """
    Return paginated job listings with optional filtering.

    Query params:
      limit   — page size (1-100, default 20)
      offset  — pagination offset (default 0)
      q       — case-insensitive keyword filter on title or company name
      tag     — filter jobs containing specific tag/skill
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

        if tag:
            tag_keyword = f"%\"{tag.lower()}\"%"
            stmt = stmt.where(func.lower(JobListing.tags_json).like(tag_keyword))

        if source:
            stmt = stmt.where(JobListing.source == source)

        stmt = stmt.order_by(JobListing.scraped_at.desc()).offset(offset).limit(limit)
        result = await session.exec(stmt)
        jobs = result.all()

    return [job.to_dict() for job in jobs]


@router.post("/scrape", response_model=ScrapeResponse)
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


@router.get("/stats", response_model=StatsResponse)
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

    last_scrape = get_last_scrape_at()
    return {
        "total_jobs": total,
        "by_source": by_source,
        "last_scrape": last_scrape.isoformat() if last_scrape else None,
    }
