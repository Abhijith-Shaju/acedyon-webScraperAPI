"""
tests/test_models.py

Unit tests for data models, property deserialization, and schema edge cases.
"""
import pytest
from app.models import JobListing, JobResponse, HealthResponse, ScrapeResponse, StatsResponse


class TestJobListingModel:
    def test_tags_property_handles_valid_json(self):
        job = JobListing(
            external_id="1",
            source="remoteok",
            title="Dev",
            company="Co",
            url="https://co.com",
            tags_json='["python", "fastapi"]',
        )
        assert job.tags == ["python", "fastapi"]

    def test_tags_property_handles_corrupted_json(self):
        """Malformed JSON string in tags_json must return [] rather than raising JSONDecodeError."""
        job = JobListing(
            external_id="1",
            source="remoteok",
            title="Dev",
            company="Co",
            url="https://co.com",
            tags_json="[invalid_json",
        )
        assert job.tags == []

    def test_tags_property_handles_none(self):
        job = JobListing(
            external_id="1",
            source="remoteok",
            title="Dev",
            company="Co",
            url="https://co.com",
            tags_json=None,
        )
        assert job.tags == []

    def test_tags_setter_serializes_to_json(self):
        job = JobListing(
            external_id="1",
            source="remoteok",
            title="Dev",
            company="Co",
            url="https://co.com",
        )
        job.tags = ["go", "docker"]
        assert job.tags_json == '["go", "docker"]'
        assert job.tags == ["go", "docker"]

    def test_to_dict_handles_none_values(self):
        job = JobListing(
            external_id="123",
            source="remoteok",
            title="Engineer",
            company="Company",
            url="https://company.com",
            location=None,
            salary_min=None,
            salary_max=None,
            posted_at=None,
        )
        d = job.to_dict()
        assert d["external_id"] == "123"
        assert d["location"] is None
        assert d["salary_min"] is None
        assert d["salary_max"] is None
        assert d["posted_at"] is None
        assert isinstance(d["scraped_at"], str)

    def test_response_models_validation(self):
        """Ensure Pydantic schemas instantiate without errors."""
        job_res = JobResponse(
            external_id="1",
            source="remoteok",
            title="Engineer",
            company="Company",
            url="https://company.com",
            tags=["python"],
            scraped_at="2026-08-18T00:00:00Z",
        )
        assert job_res.title == "Engineer"

        health_res = HealthResponse(status="ok")
        assert health_res.status == "ok"

        scrape_res = ScrapeResponse(jobs_added=5, status="ok")
        assert scrape_res.jobs_added == 5

        stats_res = StatsResponse(total_jobs=10, by_source={"remoteok": 10})
        assert stats_res.total_jobs == 10
