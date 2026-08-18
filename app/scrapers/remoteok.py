"""
app/scrapers/remoteok.py

RemoteOK scraper adapter.

Source: https://remoteok.com/api  (public JSON, no auth required)

Anti-detection notes for RemoteOK specifically:
  - The API returns a JSON array where element[0] is a legal disclaimer dict,
    not a job. We skip it.
  - RemoteOK rate-limits aggressively (429) if called more than once per
    ~30 min per IP. The scheduler enforces this; the scraper itself defers
    to http_client for backoff/retry.
  - We send a realistic User-Agent (see fingerprint.py) to avoid the
    "python-httpx/..." default that gets flagged.

Resilience:
  - On any exception (network, parse error, 429 after retries), returns []
    and logs the error. The pipeline does not crash; the scheduler retries
    on the next cycle.
  - Schema drift: we validate required fields (position, company, url) and
    skip malformed records rather than failing the entire batch.
"""
import logging
from datetime import datetime, timezone
from typing import Any

from tenacity import RetryError

from app.core.http_client import fetch
from app.models import JobListing
from app.scrapers.base import BaseScraper

logger = logging.getLogger(__name__)

REMOTEOK_API_URL = "https://remoteok.com/api"


class RemoteOKScraper(BaseScraper):
    source = "remoteok"

    async def scrape(self) -> list[JobListing]:
        """
        Fetch job listings from RemoteOK public API.

        Skips the metadata row (index 0), deduplicates by external_id,
        and normalises all fields to the JobListing schema.
        """
        try:
            response = await fetch(REMOTEOK_API_URL)
        except (RetryError, Exception) as exc:
            logger.error("RemoteOK fetch failed after retries: %s", exc)
            return []

        if response.status_code != 200:
            logger.warning(
                "RemoteOK returned non-200 status: %s", response.status_code
            )
            return []

        try:
            data: list[dict[str, Any]] = response.json()
        except Exception as exc:
            logger.error("RemoteOK JSON parse error: %s", exc)
            return []

        jobs: list[JobListing] = []
        seen_ids: set[str] = set()

        for item in data:
            # Skip the legal metadata row (no "position" key)
            if "position" not in item:
                continue

            external_id = str(item.get("id", ""))
            if not external_id or external_id in seen_ids:
                continue  # Deduplication

            title = item.get("position", "").strip()
            company = item.get("company", "").strip()
            url = item.get("url", "") or item.get("apply_url", "")

            # Validate required fields — skip if missing to handle schema drift
            if not title or not company or not url:
                logger.debug("Skipping malformed record id=%s", external_id)
                continue

            # Parse epoch timestamp
            posted_at: datetime | None = None
            epoch = item.get("epoch")
            if epoch:
                try:
                    posted_at = datetime.fromtimestamp(int(epoch), tz=timezone.utc)
                except (ValueError, OSError):
                    pass

            # Salary (stored as integers; None if absent)
            salary_min = _int_or_none(item.get("salary_min"))
            salary_max = _int_or_none(item.get("salary_max"))

            # Tags (defensive parsing against schema drift)
            raw_tags = item.get("tags")
            if isinstance(raw_tags, list):
                tags = [str(t) for t in raw_tags if t is not None and str(t).strip()]
            elif isinstance(raw_tags, str) and raw_tags.strip():
                tags = [raw_tags.strip()]
            else:
                tags = []

            job = JobListing(
                external_id=external_id,
                source=self.source,
                title=title,
                company=company,
                url=url,
                location=item.get("location"),
                description=item.get("description"),
                salary_min=salary_min,
                salary_max=salary_max,
                posted_at=posted_at,
            )
            job.tags = tags

            jobs.append(job)
            seen_ids.add(external_id)

        logger.info("RemoteOK: scraped %d listings", len(jobs))
        return jobs


def _int_or_none(value: Any) -> int | None:
    """Safely convert a value to int, returning None on failure."""
    if value is None:
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None
