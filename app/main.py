"""
app/main.py

FastAPI application entry point.

Lifespan events:
  startup  — initialise DB tables, start scheduler
  shutdown — gracefully stop scheduler
"""
import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import init_db, get_session
from app.models import JobListing
from app.scheduler import start_scheduler, stop_scheduler, run_scrape
from app.api.routes import router
from sqlmodel import select
from sqlalchemy import func

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def _seed_on_startup_if_empty() -> None:
    """Background task to fetch initial jobs if database is empty on boot."""
    if os.getenv("TESTING") == "true" or os.getenv("ENV") == "test":
        return
    try:
        async with get_session() as session:
            result = await session.exec(select(func.count(JobListing.id)))
            count = result.first() or 0
        if count == 0:
            logger.info("Database is empty on boot — triggering initial background scrape")
            await run_scrape()
    except Exception as exc:
        logger.warning("Initial startup scrape encountered an error: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    logger.info("Starting up — initialising DB and scheduler")
    init_db()  # synchronous — creates tables before any async DB calls
    start_scheduler()
    asyncio.create_task(_seed_on_startup_if_empty())
    yield
    logger.info("Shutting down — stopping scheduler")
    stop_scheduler()


app = FastAPI(
    title="Acdyon Job Scraper API",
    description=(
        "Scrapes remote job listings from RemoteOK and exposes them via a "
        "clean REST API. Built for the Acdyon Technologies engineering assessment."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(router)


@app.get("/")
async def root():
    return {
        "message": "Acdyon Job Scraper API",
        "docs": "/docs",
        "endpoints": ["/jobs", "/scrape", "/health", "/stats"],
    }
