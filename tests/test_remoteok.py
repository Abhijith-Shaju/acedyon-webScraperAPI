"""
RED: Tests for remoteok.py scraper adapter.
Uses a fixture with a realistic RemoteOK API response snapshot.
"""
import pytest
import httpx
import respx

from app.scrapers.remoteok import RemoteOKScraper

# Minimal realistic RemoteOK API response (first element is metadata, rest are jobs)
REMOTEOK_FIXTURE = [
    {"legal": "This data is provided for informational purposes only."},  # metadata row
    {
        "id": "remoteok-1",
        "epoch": 1700000000,
        "date": "2024-11-14T12:00:00Z",
        "company": "AcmeCorp",
        "company_logo": "https://remoteok.com/cdn/acme.png",
        "position": "Senior Python Engineer",
        "tags": ["python", "backend", "fastapi"],
        "logo": None,
        "description": "<p>We are looking for a Python engineer.</p>",
        "location": "Worldwide",
        "salary_min": 80000,
        "salary_max": 120000,
        "url": "https://remoteok.com/remote-jobs/remoteok-1",
        "apply_url": "https://acmecorp.com/apply",
    },
    {
        "id": "remoteok-2",
        "epoch": 1700001000,
        "date": "2024-11-14T13:00:00Z",
        "company": "BetaStartup",
        "company_logo": None,
        "position": "Frontend React Developer",
        "tags": ["react", "javascript"],
        "logo": None,
        "description": "",
        "location": "USA Only",
        "salary_min": None,
        "salary_max": None,
        "url": "https://remoteok.com/remote-jobs/remoteok-2",
        "apply_url": None,
    },
]


class TestRemoteOKScraper:
    @respx.mock
    async def test_scrape_returns_list(self):
        respx.get("https://remoteok.com/api").mock(
            return_value=httpx.Response(200, json=REMOTEOK_FIXTURE)
        )
        scraper = RemoteOKScraper()
        results = await scraper.scrape()
        assert isinstance(results, list)

    @respx.mock
    async def test_scrape_skips_metadata_row(self):
        """First element is legal metadata, not a job — must be skipped."""
        respx.get("https://remoteok.com/api").mock(
            return_value=httpx.Response(200, json=REMOTEOK_FIXTURE)
        )
        scraper = RemoteOKScraper()
        results = await scraper.scrape()
        assert len(results) == 2  # 2 jobs, not 3

    @respx.mock
    async def test_job_has_required_fields(self):
        respx.get("https://remoteok.com/api").mock(
            return_value=httpx.Response(200, json=REMOTEOK_FIXTURE)
        )
        scraper = RemoteOKScraper()
        results = await scraper.scrape()
        job = results[0]
        assert job.title == "Senior Python Engineer"
        assert job.company == "AcmeCorp"
        assert job.source == "remoteok"
        assert job.url.startswith("https://")

    @respx.mock
    async def test_tags_are_list_of_strings(self):
        respx.get("https://remoteok.com/api").mock(
            return_value=httpx.Response(200, json=REMOTEOK_FIXTURE)
        )
        scraper = RemoteOKScraper()
        results = await scraper.scrape()
        assert isinstance(results[0].tags, list)
        assert all(isinstance(t, str) for t in results[0].tags)

    @respx.mock
    async def test_missing_salary_is_none(self):
        """Jobs without salary data must not raise, just store None."""
        respx.get("https://remoteok.com/api").mock(
            return_value=httpx.Response(200, json=REMOTEOK_FIXTURE)
        )
        scraper = RemoteOKScraper()
        results = await scraper.scrape()
        job_no_salary = results[1]
        assert job_no_salary.salary_min is None
        assert job_no_salary.salary_max is None

    @respx.mock
    async def test_returns_empty_list_on_api_error(self):
        """Scraper must not crash on 429/503 — return [] and let caller handle."""
        respx.get("https://remoteok.com/api").mock(
            return_value=httpx.Response(429)
        )
        scraper = RemoteOKScraper()
        results = await scraper.scrape()
        assert results == []

    @respx.mock
    async def test_deduplication_by_id(self):
        """Duplicate job IDs in API response must yield only one record."""
        duplicate_fixture = [
            REMOTEOK_FIXTURE[0],  # metadata
            REMOTEOK_FIXTURE[1],  # job
            REMOTEOK_FIXTURE[1],  # same job again
        ]
        respx.get("https://remoteok.com/api").mock(
            return_value=httpx.Response(200, json=duplicate_fixture)
        )
        scraper = RemoteOKScraper()
        results = await scraper.scrape()
        assert len(results) == 1

    @respx.mock
    async def test_external_id_is_preserved(self):
        respx.get("https://remoteok.com/api").mock(
            return_value=httpx.Response(200, json=REMOTEOK_FIXTURE)
        )
        scraper = RemoteOKScraper()
        results = await scraper.scrape()
        assert results[0].external_id == "remoteok-1"

    @respx.mock
    async def test_fallback_to_apply_url_when_url_missing(self):
        """If 'url' is empty, fallback to 'apply_url'."""
        fixture = [
            {"legal": "metadata"},
            {
                "id": "remoteok-fallback",
                "position": "DevOps Engineer",
                "company": "CloudInc",
                "url": "",
                "apply_url": "https://cloudinc.com/careers/123",
            },
        ]
        respx.get("https://remoteok.com/api").mock(
            return_value=httpx.Response(200, json=fixture)
        )
        scraper = RemoteOKScraper()
        results = await scraper.scrape()
        assert len(results) == 1
        assert results[0].url == "https://cloudinc.com/careers/123"

    @respx.mock
    async def test_malformed_records_skipped_gracefully(self):
        """Records with empty title, whitespace company, or missing URLs must be skipped."""
        malformed_fixture = [
            {"legal": "metadata"},
            {"id": "m1", "position": "  ", "company": "Co", "url": "https://co.com"},  # whitespace title
            {"id": "m2", "position": "Valid Title", "company": "", "url": "https://co.com"},  # empty company
            {"id": "m3", "position": "Valid Title", "company": "Co", "url": ""},  # no url or apply_url
            {"id": "m4", "position": "Good Job", "company": "Good Co", "url": "https://good.com"},  # valid
        ]
        respx.get("https://remoteok.com/api").mock(
            return_value=httpx.Response(200, json=malformed_fixture)
        )
        scraper = RemoteOKScraper()
        results = await scraper.scrape()
        assert len(results) == 1
        assert results[0].external_id == "m4"

    @respx.mock
    async def test_invalid_epoch_falls_back_to_none(self):
        """Non-numeric or invalid epoch must not raise ValueError."""
        fixture = [
            {"legal": "metadata"},
            {
                "id": "e1",
                "position": "Title",
                "company": "Co",
                "url": "https://co.com",
                "epoch": "not-a-number",
            },
        ]
        respx.get("https://remoteok.com/api").mock(
            return_value=httpx.Response(200, json=fixture)
        )
        scraper = RemoteOKScraper()
        results = await scraper.scrape()
        assert len(results) == 1
        assert results[0].posted_at is None

    @respx.mock
    async def test_invalid_salary_strings_return_none(self):
        """Malformed salary strings like '120k' or 'N/A' should parse to None."""
        fixture = [
            {"legal": "metadata"},
            {
                "id": "s1",
                "position": "Title",
                "company": "Co",
                "url": "https://co.com",
                "salary_min": "100k",
                "salary_max": "N/A",
            },
        ]
        respx.get("https://remoteok.com/api").mock(
            return_value=httpx.Response(200, json=fixture)
        )
        scraper = RemoteOKScraper()
        results = await scraper.scrape()
        assert results[0].salary_min is None
        assert results[0].salary_max is None

    @respx.mock
    async def test_non_list_tags_handled_gracefully(self):
        """String tags or null tags should not raise TypeError."""
        fixture = [
            {"legal": "metadata"},
            {
                "id": "t1",
                "position": "Title 1",
                "company": "Co 1",
                "url": "https://co.com/1",
                "tags": "single-tag",
            },
            {
                "id": "t2",
                "position": "Title 2",
                "company": "Co 2",
                "url": "https://co.com/2",
                "tags": None,
            },
        ]
        respx.get("https://remoteok.com/api").mock(
            return_value=httpx.Response(200, json=fixture)
        )
        scraper = RemoteOKScraper()
        results = await scraper.scrape()
        assert results[0].tags == ["single-tag"]
        assert results[1].tags == []

    @respx.mock
    async def test_invalid_json_response_returns_empty_list(self):
        """Non-JSON response text should log error and return []."""
        respx.get("https://remoteok.com/api").mock(
            return_value=httpx.Response(200, text="<html>Cloudflare Challenge</html>")
        )
        scraper = RemoteOKScraper()
        results = await scraper.scrape()
        assert results == []
