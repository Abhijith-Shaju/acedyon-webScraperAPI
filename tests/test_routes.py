"""
tests/test_routes.py

Integration tests for FastAPI routes — /jobs, /scrape, /health, /stats.

Uses a file-based temp SQLite DB (not :memory:) because aiosqlite with
:memory: creates a new DB per connection, so tables created in one
connection are invisible to the next. A tmp file shares state.
"""
import os
import tempfile
import pytest
from httpx import AsyncClient, ASGITransport


@pytest.fixture
async def client(tmp_path):
    """
    Spin up app with a temp-file SQLite DB, yield test client, teardown.
    tmp_path is pytest's built-in per-test temp directory (unique each run).
    Creates a fresh FastAPI app per test to ensure lifespan re-triggers.
    """
    db_path = tmp_path / "test_jobs.db"
    # Use forward slashes — Windows backslashes break SQLite URL parsing
    db_url = f"sqlite+aiosqlite:///{str(db_path).replace(chr(92), '/')}"
    os.environ["DATABASE_URL"] = db_url

    # Reset engine cache so the new DATABASE_URL is picked up
    import app.database as db_module
    db_module._async_engine = None
    db_module._SessionLocal = None

    # Explicitly create tables before the app starts — guarantees they exist
    # regardless of lifespan execution order in the test event loop.
    db_module.init_db()

    # Re-create the FastAPI app fresh so lifespan is not cached
    import importlib
    import app.main as main_module
    importlib.reload(main_module)
    fastapi_app = main_module.app

    async with AsyncClient(
        transport=ASGITransport(app=fastapi_app), base_url="http://test"
    ) as ac:
        yield ac

    # Stop scheduler after each test to prevent interference
    from app import scheduler as sched_module
    sched_module.stop_scheduler()
    sched_module.last_scrape_at = None

    db_module._async_engine = None
    db_module._SessionLocal = None


class TestRootEndpoint:
    async def test_root_returns_200(self, client):
        response = await client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "docs" in data
        assert "endpoints" in data


class TestHealthEndpoint:
    async def test_health_returns_200(self, client):
        response = await client.get("/health")
        assert response.status_code == 200

    async def test_health_body_has_status_key(self, client):
        data = (await client.get("/health")).json()
        assert "status" in data
        assert data["status"] == "ok"

    async def test_health_has_last_scrape_key(self, client):
        data = (await client.get("/health")).json()
        assert "last_scrape" in data  # None on fresh start is fine


class TestJobsEndpoint:
    async def test_jobs_returns_200(self, client):
        response = await client.get("/jobs")
        assert response.status_code == 200

    async def test_jobs_returns_list(self, client):
        data = (await client.get("/jobs")).json()
        assert isinstance(data, list)

    async def test_jobs_empty_on_fresh_db(self, client):
        data = (await client.get("/jobs")).json()
        assert data == []

    async def test_jobs_pagination_params_accepted(self, client):
        response = await client.get("/jobs?limit=5&offset=0")
        assert response.status_code == 200

    async def test_jobs_invalid_limit_returns_422(self, client):
        response = await client.get("/jobs?limit=-1")
        assert response.status_code == 422

    async def test_jobs_offset_beyond_total_returns_empty(self, client):
        response = await client.get("/jobs?limit=10&offset=1000")
        assert response.status_code == 200
        assert response.json() == []

    async def test_jobs_sql_injection_safe(self, client):
        """SQL injection strings in q and tag must be treated as plain string literals."""
        response = await client.get("/jobs?q=' OR 1=1 --&tag=' OR 'a'='a")
        assert response.status_code == 200
        assert response.json() == []

    async def test_jobs_combined_filters(self, client):
        import respx
        import httpx
        from tests.test_remoteok import REMOTEOK_FIXTURE
        with respx.mock:
            respx.get("https://remoteok.com/api").mock(
                return_value=httpx.Response(200, json=REMOTEOK_FIXTURE)
            )
            await client.post("/scrape")

        response = await client.get("/jobs?q=engineer&tag=python&source=remoteok&limit=10&offset=0")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["company"] == "AcmeCorp"

    async def test_jobs_keyword_filter_accepted(self, client):
        response = await client.get("/jobs?q=python")
        assert response.status_code == 200

    async def test_jobs_tag_filter_accepted(self, client):
        response = await client.get("/jobs?tag=python")
        assert response.status_code == 200

    async def test_jobs_tag_filter_matches_correctly(self, client):
        import respx
        import httpx
        from tests.test_remoteok import REMOTEOK_FIXTURE
        with respx.mock:
            respx.get("https://remoteok.com/api").mock(
                return_value=httpx.Response(200, json=REMOTEOK_FIXTURE)
            )
            await client.post("/scrape")

        # In fixture, job 1 has tags ["python", "backend", "fastapi"], job 2 has ["react", "javascript"]
        res_python = await client.get("/jobs?tag=python")
        jobs_python = res_python.json()
        assert len(jobs_python) == 1
        assert "python" in jobs_python[0]["tags"]

        res_react = await client.get("/jobs?tag=react")
        jobs_react = res_react.json()
        assert len(jobs_react) == 1
        assert "react" in jobs_react[0]["tags"]

        res_none = await client.get("/jobs?tag=nonexistenttag")
        assert res_none.json() == []


class TestScrapeEndpoint:
    async def test_scrape_returns_200(self, client):
        import respx
        import httpx
        from tests.test_remoteok import REMOTEOK_FIXTURE
        with respx.mock:
            respx.get("https://remoteok.com/api").mock(
                return_value=httpx.Response(200, json=REMOTEOK_FIXTURE)
            )
            response = await client.post("/scrape")
        assert response.status_code == 200

    async def test_scrape_returns_count(self, client):
        import respx
        import httpx
        from tests.test_remoteok import REMOTEOK_FIXTURE
        with respx.mock:
            respx.get("https://remoteok.com/api").mock(
                return_value=httpx.Response(200, json=REMOTEOK_FIXTURE)
            )
            data = (await client.post("/scrape")).json()
        assert "jobs_added" in data
        assert isinstance(data["jobs_added"], int)

    async def test_scrape_then_jobs_not_empty(self, client):
        import respx
        import httpx
        from tests.test_remoteok import REMOTEOK_FIXTURE
        with respx.mock:
            respx.get("https://remoteok.com/api").mock(
                return_value=httpx.Response(200, json=REMOTEOK_FIXTURE)
            )
            await client.post("/scrape")
        jobs = (await client.get("/jobs")).json()
        assert len(jobs) == 2

    async def test_repeated_scrape_deduplicates_and_adds_zero(self, client):
        import respx
        import httpx
        from tests.test_remoteok import REMOTEOK_FIXTURE
        with respx.mock:
            respx.get("https://remoteok.com/api").mock(
                return_value=httpx.Response(200, json=REMOTEOK_FIXTURE)
            )
            first_run = (await client.post("/scrape")).json()
            assert first_run["jobs_added"] == 2

            second_run = (await client.post("/scrape")).json()
            assert second_run["jobs_added"] == 0

        jobs = (await client.get("/jobs")).json()
        assert len(jobs) == 2


class TestStatsEndpoint:
    async def test_stats_returns_200(self, client):
        response = await client.get("/stats")
        assert response.status_code == 200

    async def test_stats_has_total_jobs(self, client):
        data = (await client.get("/stats")).json()
        assert "total_jobs" in data

    async def test_stats_has_per_source_breakdown(self, client):
        data = (await client.get("/stats")).json()
        assert "by_source" in data
        assert isinstance(data["by_source"], dict)
