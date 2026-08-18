"""
app/core/http_client.py

Hardened async HTTP client with:
  - Randomised request delays (jitter) to avoid rate-limit triggers
  - Exponential backoff retry on transient errors (429, 503, 502, 504)
  - Respects Retry-After response header
  - Injects rotating realistic browser headers on every request

Anti-detection rationale:
  - Consistent, realistic headers reduce TLS/HTTP fingerprint surface
  - Jittered delays mimic human browsing rhythm (bots are suspiciously regular)
  - Backoff + Retry-After compliance avoids hammering and immediate bans
"""
import asyncio
import logging
import os
import random

import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
    RetryError,
    before_sleep_log,
)

from app.core.fingerprint import get_headers

logger = logging.getLogger(__name__)

MAX_RETRIES: int = 3

# HTTP status codes that are transient and worth retrying
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def _get_delay_range() -> tuple[float, float]:
    """Return min and max delay in seconds. Disabled during tests for speed."""
    if os.getenv("TESTING") == "true" or os.getenv("ENV") == "test":
        return 0.0, 0.0
    min_d = float(os.getenv("HTTP_MIN_DELAY", "1.0"))
    max_d = float(os.getenv("HTTP_MAX_DELAY", "5.0"))
    return min_d, max_d


def _is_retryable_response(exc: BaseException) -> bool:
    """Tenacity predicate: retry only on transient HTTP errors."""
    if isinstance(exc, _TransientHTTPError):
        return True
    if isinstance(exc, httpx.TransportError):
        return True
    return False


class _TransientHTTPError(Exception):
    """Raised internally when a retryable HTTP status is received."""
    def __init__(self, status_code: int):
        self.status_code = status_code
        super().__init__(f"Transient HTTP error: {status_code}")


@retry(
    retry=retry_if_exception(_is_retryable_response),
    stop=stop_after_attempt(MAX_RETRIES),
    wait=wait_exponential_jitter(initial=0.1 if os.getenv("TESTING") == "true" else 1, max=30, jitter=2),
    before_sleep=before_sleep_log(logger, logging.WARNING),
    reraise=True,
)
async def _fetch_with_retry(url: str, **kwargs) -> httpx.Response:
    """Inner fetch that raises _TransientHTTPError for tenacity to catch."""
    # Randomised delay before each request — breaks bot-detection timing patterns
    min_d, max_d = _get_delay_range()
    if max_d > 0:
        delay = random.uniform(min_d, max_d)
        if delay > 0:
            await asyncio.sleep(delay)

    headers = {**get_headers(), **kwargs.pop("headers", {})}

    async with httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        http2=False,
    ) as client:
        response = await client.get(url, headers=headers, **kwargs)

    if response.status_code in _RETRYABLE_STATUS:
        # Honour Retry-After if present (bot-friendliness signal)
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                await asyncio.sleep(float(retry_after))
            except ValueError:
                pass
        raise _TransientHTTPError(response.status_code)

    return response


async def fetch(url: str, **kwargs) -> httpx.Response:
    """
    Public entry point: fetch a URL with retry/backoff/jitter.

    Returns the httpx.Response on success.
    Raises RetryError (or the underlying exception) after MAX_RETRIES.
    Non-retryable status codes (e.g. 404) are returned as-is.
    """
    try:
        return await _fetch_with_retry(url, **kwargs)
    except _TransientHTTPError as exc:
        # All retries exhausted — propagate as RetryError for callers to handle
        raise RetryError(last_attempt=None) from exc
