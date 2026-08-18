"""
app/scrapers/base.py

Abstract base class for all scraper adapters.
Every adapter must implement scrape() -> list[JobListing].
"""
from abc import ABC, abstractmethod

from app.models import JobListing


class BaseScraper(ABC):
    """
    Contract for all scraper adapters.

    Concrete subclasses handle source-specific:
      - API endpoint / URL construction
      - Response parsing & field normalisation
      - Deduplication key (external_id + source)
    """

    source: str = ""  # Override in subclass

    @abstractmethod
    async def scrape(self) -> list[JobListing]:
        """
        Fetch and normalise job listings from the source.

        Returns an empty list on transient errors (429, network timeout)
        rather than raising, so the scheduler can log and continue.
        """
        ...
