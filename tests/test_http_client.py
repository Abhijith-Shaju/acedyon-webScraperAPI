"""
RED: Tests for http_client.py — hardened async HTTP client.
Uses respx to mock httpx calls without hitting real networks.
"""
import pytest
import httpx
import respx
from tenacity import RetryError

from app.core.http_client import fetch, MAX_RETRIES


class TestFetchSuccess:
    @respx.mock
    async def test_returns_response_on_200(self):
        respx.get("https://example.com/api").mock(
            return_value=httpx.Response(200, json={"ok": True})
        )
        response = await fetch("https://example.com/api")
        assert response.status_code == 200

    @respx.mock
    async def test_response_json_is_correct(self):
        respx.get("https://example.com/api").mock(
            return_value=httpx.Response(200, json={"jobs": [1, 2, 3]})
        )
        response = await fetch("https://example.com/api")
        assert response.json() == {"jobs": [1, 2, 3]}


class TestFetchRetryBehavior:
    @respx.mock
    async def test_retries_on_429(self):
        """Client must retry on Too Many Requests."""
        route = respx.get("https://example.com/api")
        route.side_effect = [
            httpx.Response(429),
            httpx.Response(429),
            httpx.Response(200, json={"ok": True}),
        ]
        response = await fetch("https://example.com/api")
        assert response.status_code == 200
        assert route.call_count == 3

    @respx.mock
    async def test_retries_on_503(self):
        """Transient server errors should also trigger retry."""
        route = respx.get("https://example.com/api")
        route.side_effect = [
            httpx.Response(503),
            httpx.Response(200, json={"ok": True}),
        ]
        response = await fetch("https://example.com/api")
        assert response.status_code == 200
        assert route.call_count == 2

    @respx.mock
    async def test_raises_after_max_retries_exhausted(self):
        """After MAX_RETRIES all fail, must raise rather than return garbage."""
        respx.get("https://example.com/api").mock(
            return_value=httpx.Response(429)
        )
        with pytest.raises((RetryError, Exception)):
            await fetch("https://example.com/api")

    @respx.mock
    async def test_does_not_retry_on_404(self):
        """404 is a client error (wrong URL) — no point retrying."""
        route = respx.get("https://example.com/api").mock(
            return_value=httpx.Response(404)
        )
        response = await fetch("https://example.com/api")
        assert response.status_code == 404
        assert route.call_count == 1

    @respx.mock
    async def test_sends_user_agent_header(self):
        """Every request must include a User-Agent from our pool."""
        captured = {}

        def capture(request, route):
            captured["ua"] = request.headers.get("user-agent", "")
            return httpx.Response(200, json={})

        respx.get("https://example.com/api").mock(side_effect=capture)
        await fetch("https://example.com/api")
        assert len(captured.get("ua", "")) > 10

    def test_max_retries_constant_is_reasonable(self):
        """MAX_RETRIES should be between 2 and 6 — enough but not infinite."""
        assert 2 <= MAX_RETRIES <= 6

    @respx.mock
    async def test_invalid_retry_after_header_does_not_crash(self):
        """Malformed Retry-After (e.g. string 'soon') must not raise ValueError."""
        route = respx.get("https://example.com/api")
        route.side_effect = [
            httpx.Response(429, headers={"Retry-After": "invalid-format"}),
            httpx.Response(200, json={"ok": True}),
        ]
        response = await fetch("https://example.com/api")
        assert response.status_code == 200
        assert route.call_count == 2

    @respx.mock
    async def test_custom_headers_merged_with_fingerprint(self):
        """Explicit headers passed to fetch() should be included in request."""
        captured = {}

        def capture(request, route):
            captured["x_test"] = request.headers.get("x-test-header", "")
            return httpx.Response(200, json={})

        respx.get("https://example.com/api").mock(side_effect=capture)
        await fetch("https://example.com/api", headers={"x-test-header": "test-val-123"})
        assert captured["x_test"] == "test-val-123"

    @respx.mock
    async def test_network_transport_error_triggers_retry(self):
        """Transport errors (connection drops) should be retried."""
        route = respx.get("https://example.com/api")
        route.side_effect = [
            httpx.ConnectError("Connection dropped"),
            httpx.Response(200, json={"recovered": True}),
        ]
        response = await fetch("https://example.com/api")
        assert response.status_code == 200
        assert route.call_count == 2
