"""
app/models.py

SQLModel data models for the scraper.

JobListing is both the Pydantic response model and the DB table,
keeping the schema in one place (single source of truth).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel
from sqlalchemy import UniqueConstraint
from pydantic import BaseModel


class JobListing(SQLModel, table=True):
    """
    Canonical job record stored in the database.

    external_id + source form a natural unique key to prevent duplicates
    across repeated scrape runs.
    """
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("external_id", "source", name="uq_job_external_source"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)

    # Identity
    external_id: str = Field(index=True)       # ID from the source platform
    source: str = Field(index=True)            # e.g. "remoteok"

    # Core listing fields
    title: str
    company: str
    url: str
    location: Optional[str] = None
    description: Optional[str] = None

    # Salary (stored raw; None if not provided)
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None

    # Tags stored as JSON string (SQLite has no array type)
    tags_json: Optional[str] = Field(default="[]")

    # Timestamps
    posted_at: Optional[datetime] = None
    scraped_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def tags(self) -> list[str]:
        try:
            return json.loads(self.tags_json or "[]")
        except (json.JSONDecodeError, TypeError):
            return []

    @tags.setter
    def tags(self, value: list[str]) -> None:
        self.tags_json = json.dumps(value)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "external_id": self.external_id,
            "source": self.source,
            "title": self.title,
            "company": self.company,
            "url": self.url,
            "location": self.location,
            "salary_min": self.salary_min,
            "salary_max": self.salary_max,
            "tags": self.tags,
            "posted_at": self.posted_at.isoformat() if self.posted_at else None,
            "scraped_at": self.scraped_at.isoformat(),
        }


# Pydantic Response Schemas for OpenAPI Documentation
class JobResponse(BaseModel):
    id: Optional[int] = None
    external_id: str
    source: str
    title: str
    company: str
    url: str
    location: Optional[str] = None
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    tags: list[str] = []
    posted_at: Optional[str] = None
    scraped_at: str


class HealthResponse(BaseModel):
    status: str
    last_scrape: Optional[str] = None


class ScrapeResponse(BaseModel):
    jobs_added: int
    status: str


class StatsResponse(BaseModel):
    total_jobs: int
    by_source: dict[str, int]
    last_scrape: Optional[str] = None
