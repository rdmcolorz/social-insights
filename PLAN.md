# Social Insights — Implementation Plan

**Date:** 2026-02-27
**Runtime:** FastAPI (Python) + HTML/JS dashboard
**Data Sources:** X (Twitter) API v2, Meta Graph API (Facebook public pages), Threads API
**AI Models:** Claude claude-sonnet-4-6 (Anthropic) or GPT-4 (OpenAI) — swappable via env config

---

## 1. Project Directory Structure

```
social-insights/
├── .env                          # All API keys and config (never committed)
├── .env.example                  # Template for .env — committed to repo
├── .gitignore
├── requirements.txt
├── README.md
├── PLAN.md                       # This file
│
├── main.py                       # FastAPI app entry point, lifespan, router inclusion
├── database.py                   # SQLAlchemy engine, SessionLocal, Base
├── models.py                     # All SQLAlchemy ORM models
├── schemas.py                    # Pydantic request/response schemas
├── config.py                     # Settings via pydantic-settings / BaseSettings
├── dependencies.py               # Shared FastAPI dependencies (get_db, etc.)
│
├── routers/
│   ├── __init__.py
│   ├── collections.py            # POST /collections/run, GET /collections
│   ├── insights.py               # GET /insights, GET /insights/{id}
│   ├── briefs.py                 # GET /briefs, GET /briefs/{id}, POST /briefs/generate
│   └── dashboard.py              # GET / — serves the HTML dashboard
│
├── collectors/
│   ├── __init__.py
│   ├── base.py                   # Abstract base class for all collectors
│   ├── twitter.py                # X API v2 collector (tweepy)
│   ├── facebook.py               # Meta Graph API collector (requests)
│   └── threads.py                # Threads API collector (requests)
│
├── analysis/
│   ├── __init__.py
│   ├── pipeline.py               # Orchestrates full analysis run end-to-end
│   ├── classifier.py             # Classifies posts: pain point, feature req, trend, competitor
│   ├── aggregator.py             # Groups and deduplicates signals across sources
│   └── ai_client.py              # Unified AI client — Claude or OpenAI, swapped via config
│
├── scheduler.py                  # APScheduler setup; registers periodic collection jobs
│
└── static/
    ├── index.html                # Main dashboard page
    ├── brief.html                # Feature brief detail page
    ├── app.js                    # Vanilla JS — fetches API, renders charts/tables
    └── styles.css                # Minimal CSS (Pico CSS from CDN + overrides)
```

**What is NOT included (intentional simplicity):**
- No Alembic migrations (`Base.metadata.create_all()` on startup)
- No authentication (internal tool)
- No Docker (run locally with `uvicorn`)
- No message queue (APScheduler in-process is sufficient)

---

## 2. Key Python Modules

### `config.py`
Loads all secrets and runtime switches from `.env` using `pydantic-settings`. Every other module imports `settings` from here.

```python
from pydantic_settings import BaseSettings
from typing import Literal

class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./social_insights.db"
    AI_PROVIDER: Literal["claude", "openai"] = "claude"
    ANTHROPIC_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    AI_MODEL: str = "claude-sonnet-4-6"
    X_BEARER_TOKEN: str = ""
    META_APP_ID: str = ""
    META_APP_SECRET: str = ""
    META_ACCESS_TOKEN: str = ""
    THREADS_ACCESS_TOKEN: str = ""
    FACEBOOK_PAGE_IDS: str = ""          # comma-separated public page IDs
    COLLECTION_INTERVAL_HOURS: int = 6
    POSTS_PER_SOURCE: int = 100

    class Config:
        env_file = ".env"

settings = Settings()
```

### `analysis/ai_client.py`
Single seam for swapping AI providers. Returns plain string response.

```python
def get_ai_response(system_prompt: str, user_prompt: str) -> str:
    if settings.AI_PROVIDER == "claude":
        # anthropic.Anthropic().messages.create(...)
    elif settings.AI_PROVIDER == "openai":
        # OpenAI().chat.completions.create(...)
```

### `collectors/base.py`
Abstract interface all three collectors must implement:
```python
class BaseCollector(ABC):
    source_name: str  # "twitter", "facebook", "threads"

    @abstractmethod
    def collect(self, query: str, max_results: int) -> List[RawPostCreate]:
        ...
```

### `analysis/pipeline.py`
Orchestrates end-to-end (each step idempotent):
```
collect() → classify unprocessed posts → aggregate into signal groups → generate brief
```

---

## 3. Data Models (SQLite / SQLAlchemy)

### `raw_posts`
Every post fetched from any source before classification.

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `source` | String(20) | `"twitter"`, `"facebook"`, `"threads"` |
| `external_id` | String(100) | Platform post ID — unique per source |
| `text` | Text | Full post text |
| `author_handle` | String(100) | @handle or page name |
| `likes` | Integer | Default 0 |
| `shares` | Integer | Retweets/reposts |
| `replies` | Integer | Default 0 |
| `url` | String(500) | Permalink |
| `posted_at` | DateTime | When published |
| `fetched_at` | DateTime | When we collected it |
| `is_classified` | Boolean | Default False — pipeline flag |

Unique constraint on `(source, external_id)` — prevents duplicates on re-runs.

### `signals`
One row per classified post.

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `raw_post_id` | FK → `raw_posts.id` | |
| `category` | String(30) | `pain_point`, `feature_request`, `competitor_mention`, `general_trend`, `other` |
| `summary` | Text | AI 1-sentence signal summary |
| `keywords` | Text | JSON array of 3–5 keywords |
| `competitor_name` | String(100) | Nullable |
| `confidence` | Float | 0.0–1.0 |
| `classified_at` | DateTime | |

### `signal_groups`
Aggregated clusters of semantically similar signals.

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `category` | String(30) | |
| `theme` | String(200) | e.g., "Slow onboarding flow" |
| `signal_count` | Integer | Posts in this group |
| `signal_strength` | Float | Weighted score (see formula below) |
| `sources` | Text | JSON array: `["twitter","threads"]` |
| `top_examples` | Text | JSON array of 3–5 post excerpts |
| `created_at` | DateTime | |
| `updated_at` | DateTime | |

**Signal strength formula:**
```python
engagement_score = min((avg_likes + avg_shares * 2 + avg_replies) / 100, 1.0)
source_diversity = len(unique_sources) / 3.0
signal_strength = (count * 0.5) + (engagement_score * 0.3) + (source_diversity * 0.2)
```

### `feature_briefs`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `title` | String(200) | "Feature Brief — 2026-02-27" |
| `generated_at` | DateTime | |
| `ai_provider` | String(20) | Which AI generated it |
| `ai_model` | String(50) | Model ID used |
| `summary_md` | Text | Full brief in Markdown |
| `signal_group_ids` | Text | JSON array of input group IDs |
| `status` | String(20) | `generating`, `complete`, `failed` |

### `collection_runs`
Audit log of every collection execution.

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `started_at` | DateTime | |
| `finished_at` | DateTime | Nullable |
| `status` | String(20) | `running`, `complete`, `failed` |
| `sources_run` | Text | JSON array |
| `posts_collected` | Integer | New posts saved this run |
| `error_message` | Text | Nullable |

---

## 4. API Endpoints (FastAPI)

### Dashboard
| Method | Path | Description |
|---|---|---|
| `GET` | `/` | Serves `static/index.html` |
| `GET` | `/brief/{id}` | Serves `static/brief.html` |

### Collections (`/api/collections`)
| Method | Path | Description |
|---|---|---|
| `POST` | `/collections/run` | Trigger full pipeline run (BackgroundTask) |
| `GET` | `/collections` | List all runs, newest first |
| `GET` | `/collections/{id}` | Get specific run |

### Insights (`/api/insights`)
| Method | Path | Description |
|---|---|---|
| `GET` | `/insights` | List SignalGroups sorted by `signal_strength` desc. Supports `?category=pain_point&limit=50` |
| `GET` | `/insights/{id}` | Get single SignalGroup with examples |
| `GET` | `/insights/stats` | Summary counts: posts by source, signals by category, last run |

### Briefs (`/api/briefs`)
| Method | Path | Description |
|---|---|---|
| `GET` | `/briefs` | List all briefs, newest first |
| `GET` | `/briefs/{id}` | Get full brief including `summary_md` |
| `POST` | `/briefs/generate` | Generate new brief from top signal groups. Accepts `?top_n=20` |

---

## 5. Dashboard Pages

**Technology:** Plain HTML + Vanilla JS. No build step. CDN-loaded only:
- [Pico CSS](https://picocss.com) — classless minimal styling
- [Chart.js](https://www.chartjs.org) — bar charts
- [Marked.js](https://marked.js.org) — render AI Markdown in browser

### `static/index.html` — Main Dashboard

1. **Header bar** — title, "Run Collection Now" button, last-run timestamp
2. **Stats row** — 4 cards: Total Posts, Posts This Week, Signal Groups, Briefs Generated
3. **Signal Distribution chart** — horizontal bar chart by category (Chart.js)
4. **Top Insights table** — Rank | Theme | Category | Signal Strength | Sources | Post Count
5. **Recent Briefs** — cards with title, date, "View Brief" button
6. **Collection Log** — collapsible table of recent runs with status badges

### `static/brief.html` — Feature Brief Detail

Reads `?id=N`, calls `GET /api/briefs/{id}`, renders:
1. Title, date, AI model used
2. Full Markdown brief rendered via Marked.js
3. Back to Dashboard link

---

## 6. AI Analysis Pipeline

### Step 1: Collection
All three collectors run concurrently (`ThreadPoolExecutor`, 3 threads). Duplicates skipped via DB unique constraint.

### Step 2: Classification
Batches of 20 unclassified posts → AI → structured JSON back.

**System prompt:**
```
You are a product intelligence analyst. Classify social media posts to surface
user pain points, feature requests, competitor mentions, and market trends.

For each post return JSON:
- "id": post ID
- "category": pain_point | feature_request | competitor_mention | general_trend | other
- "summary": single sentence describing the core signal
- "keywords": array of 3-5 keywords
- "competitor_name": competitor name or null
- "confidence": float 0.0-1.0

Return a JSON array only. No explanation text.
```

### Step 3: Aggregation
Groups signals by category + keyword overlap (2+ shared keywords = same group).
Computes `signal_strength`, stores top 5 post examples per group.

### Step 4: Brief Generation
Top N signal groups → AI → Markdown feature brief saved to `FeatureBrief.summary_md`.

**Brief structure:**
```
# Feature Brief — [DATE]
## Executive Summary
## Priority Feature Ideas
  ### [Feature Idea Title]
  Signal Strength | Category | Sources
  User Signal | Proposed Feature | Why Now
## Competitor Landscape (if applicable)
## Recommended Next Steps
```

---

## 7. Implementation Phases

### Phase 1 — Foundation
Goal: App boots, DB created, config loads.
- `requirements.txt`, `.env.example`, `.gitignore`
- `config.py`, `database.py`, `models.py`, `dependencies.py`
- `main.py` with lifespan (DB table creation on startup)
- `routers/dashboard.py` serving placeholder `static/index.html`

### Phase 2 — Data Collection
Goal: All three collectors fetch real posts and save to DB.
- `collectors/base.py`, `twitter.py`, `facebook.py`, `threads.py`
- `routers/collections.py` — trigger + list runs
- `CollectionRun` audit logging

### Phase 3 — AI Analysis
Goal: Posts classified, signals grouped, queryable via API.
- `analysis/ai_client.py` (Claude + OpenAI paths)
- `analysis/classifier.py` — batch classification
- `analysis/aggregator.py` — keyword grouping + scoring
- `analysis/pipeline.py` — `run_full_pipeline()`
- `routers/insights.py`

### Phase 4 — Brief Generation
Goal: One-click Markdown feature brief.
- Brief generation in `pipeline.py`
- `routers/briefs.py`
- Error handling for `status="failed"`

### Phase 5 — Dashboard UI
Goal: Full browser workflow.
- `static/index.html`, `styles.css`, `app.js`
- `static/brief.html` with Marked.js rendering
- End-to-end browser test

### Phase 6 — Scheduling + Hardening
Goal: Automated runs, error handling, production-ready.
- `scheduler.py` wired into `main.py` lifespan
- Retry/backoff for rate limits (429 responses)
- Error logging to `CollectionRun.error_message`
- `README.md` with setup instructions

---

## 8. Environment Variables (`.env.example`)

```bash
# Database
DATABASE_URL=sqlite:///./social_insights.db

# AI Provider: "claude" or "openai"
AI_PROVIDER=claude
AI_MODEL=claude-sonnet-4-6
ANTHROPIC_API_KEY=
OPENAI_API_KEY=

# X (Twitter) API v2 — Bearer Token
X_BEARER_TOKEN=

# Meta / Facebook
META_APP_ID=
META_APP_SECRET=
META_ACCESS_TOKEN=
FACEBOOK_PAGE_IDS=          # comma-separated public page IDs

# Threads API — User access token from Meta OAuth
THREADS_ACCESS_TOKEN=

# Scheduling
COLLECTION_INTERVAL_HOURS=6
POSTS_PER_SOURCE=100
```

---

## 9. Dependencies

```
fastapi>=0.115.0
uvicorn[standard]>=0.32.0
sqlalchemy>=2.0.0
pydantic-settings>=2.0.0
python-dotenv>=1.0.0
tweepy>=4.14.0
requests>=2.32.0
anthropic>=0.40.0
openai>=1.50.0
apscheduler>=3.10.0
```

**Frontend (CDN, no install):**
- Pico CSS: `https://cdn.jsdelivr.net/npm/@picocss/pico@2/css/pico.min.css`
- Chart.js: `https://cdn.jsdelivr.net/npm/chart.js`
- Marked.js: `https://cdn.jsdelivr.net/npm/marked/marked.min.js`

---

## API Access Notes

**X (Twitter) API v2:** Basic plan ($100/mo) needed for meaningful research volume. `search_recent_tweets` (last 7 days). Native trending endpoint not available — use high-engagement search queries instead, let AI surface themes.

**Meta Graph API (Facebook):** Long-lived App Access Token. Read public page feeds only — not arbitrary user posts. Configure 5–10 relevant public pages via `FACEBOOK_PAGE_IDS`.

**Threads API:** Available at `graph.threads.net/v1.0`. Keyword search requires a Threads user access token via Meta OAuth. Search endpoint available since September 2025.
