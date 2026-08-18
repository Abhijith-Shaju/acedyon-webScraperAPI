# Acdyon Job Scraper API

A production-grade job listing scraper backend built for the Acdyon Technologies
engineering assessment (Part 1).

## What it does

Pulls remote job listings from [RemoteOK](https://remoteok.com/api) (a public,
ToS-compliant JSON API) and exposes them via a clean REST API. The design
demonstrates the same anti-detection and resilience patterns that would apply
to harder targets — see `DECISIONS.md`.

## Live Demo

`https://<your-render-url>/docs` — interactive OpenAPI docs

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | API root & endpoint index |
| GET | `/jobs` | Paginated job listings (filterable) |
| POST | `/scrape` | Trigger an immediate scrape |
| GET | `/health` | Liveness + last scrape timestamp |
| GET | `/stats` | Total jobs + per-source counts |

### Query params for `GET /jobs`
- `limit` (int, 1-100, default 20)
- `offset` (int, default 0)
- `q` (string) — keyword filter on title or company
- `source` (string) — e.g. `remoteok`

## Local Setup

```bash
# Clone and install
git clone <repo>
cd acdyon-scraper
pip install -r requirements.txt

# Run
uvicorn app.main:app --reload

# Open API docs
open http://localhost:8000/docs

# Trigger first scrape
curl -X POST http://localhost:8000/scrape

# List jobs
curl http://localhost:8000/jobs
```

## Running Tests

```bash
pytest -v
```

All tests use `respx` to mock HTTP — no real network calls required.

## Deploy to Render

1. Push to GitHub
2. Create a new **Web Service** on [render.com](https://render.com)
3. Connect the repo — Render auto-detects `render.yaml`
4. Hit **Deploy**
5. After deploy: `POST /scrape` to seed the database

## Architecture

```
FastAPI App
├── /jobs, /scrape, /health, /stats  (routes.py)
├── Ingestion Engine
│   ├── BaseScraper (abstract)
│   └── RemoteOKScraper
│       └── HTTP Client (httpx + tenacity retry + UA rotation)
├── APScheduler (scrape every 30 min)
└── SQLite via SQLModel + aiosqlite
```

See `DECISIONS.md` for the full design document.
