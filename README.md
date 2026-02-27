# Social Insights

A self-hosted tool that collects social media posts from X (Twitter), Facebook, and Threads, classifies them with AI, and generates prioritized feature briefs for product teams.

## Quick Start

```bash
# 1. Clone and enter the repo
cd social-insights

# 2. Create a virtual environment
python -m venv .venv && source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure secrets
cp .env.example .env
# Edit .env and fill in your API keys

# 5. Run
uvicorn main:app --reload
```

Open http://localhost:8000 in your browser.

## Configuration (`.env`)

| Variable | Description |
|---|---|
| `AI_PROVIDER` | `claude` (default) or `openai` |
| `AI_MODEL` | Model ID — default `claude-sonnet-4-6` |
| `ANTHROPIC_API_KEY` | Required if `AI_PROVIDER=claude` |
| `OPENAI_API_KEY` | Required if `AI_PROVIDER=openai` |
| `X_BEARER_TOKEN` | X (Twitter) API v2 Bearer Token — Basic plan required |
| `META_ACCESS_TOKEN` | Long-lived Facebook App/Page access token |
| `FACEBOOK_PAGE_IDS` | Comma-separated public Facebook page IDs to monitor |
| `THREADS_ACCESS_TOKEN` | Threads user access token via Meta OAuth |
| `COLLECTION_INTERVAL_HOURS` | How often the scheduler runs (default: 6) |
| `POSTS_PER_SOURCE` | Posts fetched per source per run (default: 100) |

## API Keys Setup

### X (Twitter) API v2
1. Apply for access at https://developer.twitter.com
2. Create a project and app
3. Copy the **Bearer Token** → `X_BEARER_TOKEN`
4. Basic plan ($100/mo) required for meaningful search volume

### Meta / Facebook
1. Create a Meta app at https://developers.facebook.com
2. Generate a long-lived **App Access Token** or **Page Access Token**
3. Copy it → `META_ACCESS_TOKEN`
4. Find public page IDs to monitor and add them comma-separated → `FACEBOOK_PAGE_IDS`

### Threads
1. Through the same Meta app, enable Threads API access
2. Complete OAuth flow to get a user access token
3. Copy it → `THREADS_ACCESS_TOKEN`

### Claude (Anthropic)
1. Sign up at https://console.anthropic.com
2. Create an API key → `ANTHROPIC_API_KEY`

## Usage

### Dashboard
- **Run Collection** — manually triggers a full data collection + AI classification + aggregation
- **Generate Brief** — creates a prioritized Markdown feature brief from current top signals
- **Signal Distribution** chart shows breakdown by category
- **Top Insights** table ranks signal groups by strength
- **Collection Log** tracks all runs with status and error messages

### API Endpoints

```
GET  /api/insights/stats          # Summary counts
GET  /api/insights                # List signal groups (sorted by signal_strength)
GET  /api/insights/{id}           # Single signal group
POST /api/collections/run         # Trigger collection (returns immediately, runs in background)
GET  /api/collections             # List collection runs
GET  /api/briefs                  # List feature briefs
GET  /api/briefs/{id}             # Get brief with full Markdown content
POST /api/briefs/generate         # Generate new brief (?top_n=20)
```

## Architecture

```
main.py              FastAPI app + scheduler startup
config.py            All settings loaded from .env
models.py            SQLAlchemy ORM models (SQLite)
collectors/          Twitter, Facebook, Threads data fetchers
analysis/
  ai_client.py       Swappable Claude / OpenAI client
  classifier.py      Batch post classification (AI)
  aggregator.py      Signal grouping + strength scoring
  pipeline.py        End-to-end orchestration
scheduler.py         APScheduler background runs
static/              Dashboard HTML/JS/CSS
```

## Data Model

- **RawPost** — every collected post, deduplicated by `(source, external_id)`
- **Signal** — AI-classified version of each post
- **SignalGroup** — clustered signals sharing keywords, ranked by strength
- **FeatureBrief** — AI-generated Markdown brief from top signal groups
- **CollectionRun** — audit log of every pipeline execution
