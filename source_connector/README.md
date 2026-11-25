# Social Media Surfing — PolicyBazaar Mention Tracker

Scan collected LinkedIn/Twitter posts for where **PolicyBazaar** is tagged or
mentioned, turn each into a structured record, and store it in SQLite.

Pure Python standard library — **no installs, no API keys, free to run.**

## How it works (for now)
1. **You collect** posts (search LinkedIn/Twitter for PolicyBazaar) into a CSV/JSON.
2. **`ingest`** loads them, **`extract`** structures them (detects PB tag/mention,
   sentiment, hashtags, engagement), **`store`** saves to `data/posts.db`.
3. Later, automated sources (paid API / listening tool) plug in behind the same
   structure — nothing downstream changes.

## Structure
```
ingest/   load raw posts from CSV/JSON
extract/  raw post -> structured record (PB detection, sentiment, hashtags)
store/    SQLite schema + read/write
data/     your raw drops + posts.db
tests/    pipeline tests
main.py   CLI entry point
```

## Try it
```bash
cd "social media surfing"

# 1. Ingest the included sample data
python3 main.py ingest data/sample_posts.csv

# 2. See the PolicyBazaar mentions it found
python3 main.py list

# 3. Quick summary
python3 main.py stats

# Run the tests
python3 tests/test_pipeline.py     # or: python3 -m pytest -q
```

## API services (call them → they scrape / read / reply → return JSON)

Managed with **uv** (no conda). One-time setup from this folder:
```bash
cd source_connector
uv sync                              # create .venv + install deps
uv run playwright install chromium   # browser binary, needed for scraping
```

> **Credentials/settings live in `shared/.env`** (copy `shared/.env.example`) — the
> collectors read it from `source_connector/shared/.env`, *not* the connector root,
> alongside the saved login session in `shared/.auth/`. If `LINKEDIN_EMAIL` etc. aren't
> there, a scrape will fall back to prompting `Dummy LinkedIn email:` on the console.

Run each service in its own terminal (they each drive the one shared browser
session, so each is single-flight):
```bash
# Collector — scrape posts                    →  http://localhost:8001/docs
uv run --directory collector_api uvicorn api:app           --host 0.0.0.0 --port 8001
# Metrics   — like/comment counts for one post →  http://localhost:8003/docs
uv run --directory metrics_api  uvicorn metrics_api:app    --host 0.0.0.0 --port 8003
# Comment   — publish a reply on a post        →  http://localhost:8002/docs
uv run --directory comment_api  uvicorn comment_api:app    --host 0.0.0.0 --port 8002
```

Endpoints:
| Service | Method | Path | Does |
|---------|--------|------|------|
| collector | GET  | `/health` | liveness check |
| collector | GET  | `/posts?category=review&tagged=false&limit=100` | stored posts as JSON |
| collector | GET  | `/reviews` | stored customer reviews (hiring excluded) |
| collector | POST | `/collect` | run the scraper now, return fresh posts |
| metrics   | GET  | `/metrics?post_url=&platform=` | like + comment counts for one post |
| comment   | POST | `/comment` | publish a reply/comment on a post |

```bash
# Trigger a live collection and get the data back:
curl -X POST http://localhost:8001/collect -H "Content-Type: application/json" \
     -d '{"source":"linkedin","terms":["policybazaar claim"],"max_age_minutes":60,"store":true}'
```
Optional auth: set `API_KEY` in `.env`; callers then send header `X-API-Key: <key>`.

> The escalation app drives all three services over HTTP from its **Connectors**
> page (`/api/connectors/*`). Point it at these URLs via `CONNECTOR_*` in the
> app's `.env` (defaults already match the ports above).

Note: `/collect` runs a full browser scrape (~30–60s) and only one runs at a
time. Each post returned includes: `author_name, author_handle, author_url,
followers, post_url, posted_at, text, likes, comments, shares, attachments[],
category, sentiment, pb_tagged, hashtags`. `followers` and `post_url` are often
null — LinkedIn doesn't expose them on search results (see below).

## The structured record (per post)
`platform, author_name, author_handle, post_url, posted_at, text,
pb_mention_type (tag|mention|none), pb_tagged, pb_mentioned, sentiment,
likes, comments, shares, hashtags, collected_at`

Add your own posts by copying `data/sample_posts.csv`'s columns.
