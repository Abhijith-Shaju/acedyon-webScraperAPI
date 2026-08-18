"""
RED: Tests for fingerprint.py — header/UA rotation pool.
These tests define the contract BEFORE implementation.
"""
import pytest
from app.core.fingerprint import get_headers, USER_AGENTS


class TestUserAgentPool:
    def test_ua_pool_has_at_least_five_entries(self):
        """Pool must be large enough to provide meaningful rotation."""
        assert len(USER_AGENTS) >= 5

    def test_all_ua_strings_are_non_empty(self):
        for ua in USER_AGENTS:
            assert isinstance(ua, str) and len(ua) > 20

    def test_ua_pool_contains_chrome_and_firefox(self):
        ua_text = " ".join(USER_AGENTS).lower()
        assert "chrome" in ua_text
        assert "firefox" in ua_text


class TestGetHeaders:
    def test_returns_dict(self):
        headers = get_headers()
        assert isinstance(headers, dict)

    def test_user_agent_key_present(self):
        headers = get_headers()
        assert "User-Agent" in headers

    def test_user_agent_is_from_pool(self):
        """Every returned UA must be in the known pool."""
        for _ in range(20):  # Multiple calls to test rotation
            headers = get_headers()
            assert headers["User-Agent"] in USER_AGENTS

    def test_required_browser_headers_present(self):
        headers = get_headers()
        required = {"Accept", "Accept-Language", "Connection"}
        assert required.issubset(headers.keys())

    def test_accept_header_includes_html(self):
        headers = get_headers()
        assert "text/html" in headers["Accept"]

    def test_headers_vary_across_calls(self):
        """With 5+ UAs in pool, 30 calls should have at least 2 distinct UAs."""
        seen = {get_headers()["User-Agent"] for _ in range(30)}
        assert len(seen) >= 2

    def test_connection_header_not_close(self):
        """Bots often send Connection: close; real browsers keep-alive."""
        headers = get_headers()
        conn = headers.get("Connection", "keep-alive")
        assert conn.lower() != "close"
