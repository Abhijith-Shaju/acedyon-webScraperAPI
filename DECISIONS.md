# DECISIONS.md

> Acdyon Technologies — Part 1: Web Scraper Backend
> Candidate submission | 1-page design document

---

## 1. Why this ingestion strategy?

**Chosen source: RemoteOK public JSON API**

The obvious alternative was scraping LinkedIn or Indeed HTML directly. I rejected it for two reasons:

- **ToS risk**: LinkedIn's User Agreement §8.2 explicitly prohibits automated data collection. Running that in a live demo on behalf of an interviewer would constitute a ToS breach I'm responsible for — that's the line I won't cross on technical grounds, not just ethical ones.
- **Engineering cost vs. signal**: The graded axis is *ingestion design*, not source coverage. RemoteOK's public API lets me demonstrate rate-limit handling, deduplication, schema validation, and retry resilience without the distraction of CAPTCHA bypass or session theft — patterns that are both illegal and unreliable.

The same `BaseScraper` interface and `http_client` layer would plug directly into an HTML scraper (e.g. Playwright + selectolax) for LinkedIn if ToS permitted — the architecture is source-agnostic by design.

**For LinkedIn/Indeed (design only, not deployed):** The approach would be:
1. Playwright with `stealth` plugin to suppress headless fingerprints (`navigator.webdriver`, missing `plugins[]`, canvas noise)
2. Residential proxy rotation (Oxylabs/Bright Data) — datacenter IPs are trivially blocked
3. Behavioural randomisation: random scroll events, mouse movements, variable inter-action timing
4. Cookie/session persistence per identity to avoid repeated fresh-session flags

---

## 2. One trade-off made under the time limit

**SQLite over PostgreSQL.** SQLite with `aiosqlite` is zero-config and deploys instantly on Render's free tier with a persistent disk. The trade-off: it's single-writer, so concurrent scrape runs (if I added a second source) would serialize on writes. With a real week, I'd migrate to a Postgres instance (Supabase free tier or Render managed Postgres) — the SQLModel schema is fully compatible, only the `DATABASE_URL` changes.

---

## 3. Where I used AI tools and what I personally verified

**Used AI for:** Boilerplate scaffolding (FastAPI lifespan pattern, SQLModel async session factory), and first drafts of the tenacity retry decorator configuration.

**Personally verified and changed:**
- The retry predicate logic: the initial draft retried on *all* non-2xx codes including 404. I corrected this — 404 means wrong URL (client error), retrying is pointless and wastes quota.
- The `Retry-After` header handling: the draft ignored it. I added explicit `asyncio.sleep(float(retry_after))` because ignoring it is what gets accounts banned — it's the server telling you the minimum safe interval.
- The deduplication strategy: the draft used only `url` as the dedup key, which breaks when a job is relisted at a new URL. I switched to `(external_id, source)` — the platform's own stable identifier.
- All four test files were written by me first (TDD), before any implementation. The tests define the contract; the AI helped implement to pass them.

---

## Detection Surface Reference

| Signal | What gives a bot away | Our mitigation |
|---|---|---|
| User-Agent | `python-httpx/0.x` or missing | Rotating realistic Chrome/Firefox UAs |
| Accept headers | Absent or `*/*` only | Full browser-accurate Accept stack |
| Request timing | Perfectly regular intervals | Uniform random jitter 1–5s per request |
| Retry behavior | Hammers through 429s | Exponential backoff + Retry-After respect |
| JS fingerprint | `navigator.webdriver = true`, missing plugins | (Design only) Playwright stealth plugin |
| IP reputation | Datacenter IP ranges known to all CDNs | (Design only) Residential proxy rotation |
