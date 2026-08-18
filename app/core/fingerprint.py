"""
app/core/fingerprint.py

User-Agent and header rotation pool.
Provides realistic browser headers to reduce bot-detection surface.

Detection surface mitigated:
- Missing/generic User-Agent strings
- Absent Accept / Accept-Language / Accept-Encoding headers (instant bot flag)
- Connection: close (real browsers use keep-alive)
"""
import random

# Pool of real, recent browser UAs (Chrome + Firefox on Win/Mac/Linux).
# Maintaining diversity avoids fingerprinting on a single static UA.
USER_AGENTS: list[str] = [
    # Chrome 124 – Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    # Chrome 124 – macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    # Chrome 123 – Linux
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    # Firefox 125 – Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) "
    "Gecko/20100101 Firefox/125.0",
    # Firefox 125 – macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14.4; rv:125.0) "
    "Gecko/20100101 Firefox/125.0",
    # Firefox 124 – Linux
    "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:124.0) "
    "Gecko/20100101 Firefox/124.0",
    # Edge 124 – Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0",
    # Safari 17 – macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
]

# Accept header variants per browser family
_CHROME_ACCEPT = (
    "text/html,application/xhtml+xml,application/xml;q=0.9,"
    "image/avif,image/webp,image/apng,*/*;q=0.8,"
    "application/signed-exchange;v=b3;q=0.7"
)
_FIREFOX_ACCEPT = (
    "text/html,application/xhtml+xml,application/xml;q=0.9,"
    "image/avif,image/webp,*/*;q=0.8"
)

_COMMON_HEADERS = {
    "Accept-Language": "en-US,en;q=0.9",
    # NOTE: Accept-Encoding is intentionally NOT set here.
    # httpx manages gzip/br decompression automatically when it sets this
    # header itself. Manually injecting it bypasses httpx's decompression
    # and causes UnicodeDecodeError on compressed responses.
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}


def get_headers() -> dict[str, str]:
    """
    Return a randomised set of realistic browser request headers.

    Rotates through the UA pool and sets matching Accept header
    based on browser family. Every call may return a different UA.
    """
    ua = random.choice(USER_AGENTS)

    if "Firefox" in ua:
        accept = _FIREFOX_ACCEPT
    else:
        accept = _CHROME_ACCEPT

    return {
        "User-Agent": ua,
        "Accept": accept,
        **_COMMON_HEADERS,
    }
