"""
app/main.py

FastAPI application entry point.

Lifespan events:
  startup  — initialise DB tables, start scheduler
  shutdown — gracefully stop scheduler
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import init_db
from app.scheduler import start_scheduler, stop_scheduler
from app.api.routes import router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    logger.info("Starting up — initialising DB and scheduler")
    init_db()  # synchronous — creates tables before any async DB calls
    start_scheduler()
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
