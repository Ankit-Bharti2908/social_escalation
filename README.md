# Escalation Agent v2

Multi-channel complaint intake & adjudication backend, rebuilt from scratch on the
`backend-v2` branch (v1 is preserved on `master`).

**Stack:** FastAPI · SQLite (stdlib `sqlite3`) · Pydantic v2 · LangGraph · uv.

## Run

```bash
uv sync                                  # install deps into .venv
uv run uvicorn app.main:app --reload     # serves on http://127.0.0.1:8000
```

- Health check: `GET /health`
- Swagger UI: http://127.0.0.1:8000/docs

## Entries

The first thing the system does is accept an **entry**: one inbound complaint/mention from a
channel. Channels supported today: `email`, `linkedin`, `x`. Each has its own validated payload
(discriminated on the `channel` field); all are normalized into a single `entries` row with a
shared shape (`author_handle`, `content`, `url`, …) plus a `metadata` blob for channel-specific
extras (email recipients & cc; LinkedIn collector fields — author_url, followers, `pb_*` flags,
collector `category`/`sentiment`, engagement; X follower count & engagement). The LinkedIn input
mirrors the collector payload and accepts its `platform` key for the channel tag.

```bash
# email (to_addresses / cc may list several recipients)
curl -X POST localhost:8000/api/entries -H 'content-type: application/json' -d '{
  "channel": "email",
  "from_address": "user@example.com",
  "to_addresses": ["support@insurer.com", "grievance@insurer.com"],
  "subject": "Claim delayed",
  "body": "My health claim has been pending for 10 days."
}'

# x (twitter)
curl -X POST localhost:8000/api/entries -H 'content-type: application/json' -d '{
  "channel": "x",
  "handle": "@angry_user",
  "text": "@insurer my claim is stuck!",
  "followers": 4200, "likes": 120
}'

# linkedin (mirrors the collector payload; `platform` or `channel` both work for the tag)
curl -X POST localhost:8000/api/entries -H 'content-type: application/json' -d '{
  "platform": "linkedin",
  "author_name": "Iram Shama",
  "author_handle": "iram-shama-1b4580156",
  "author_url": "https://www.linkedin.com/in/iram-shama-1b4580156/",
  "post_url": "https://www.linkedin.com/posts/iram-shama-1b4580156_x-7473719428128382976-vDKr/",
  "posted_at": "1h", "category": "review", "sentiment": "positive",
  "text": "Thankful lines for Ragini yadav ...",
  "likes": 1, "comments": 0, "shares": 0
}'
```

- `GET /api/entries` — list (optional `?channel=email|linkedin|x`, `?limit=`, `?offset=`)
- `GET /api/entries/{id}` — fetch one

### Deduplication

Intake is **idempotent** — the same event is never stored twice. Before inserting, each
entry is reduced to a `dedup_key` from the strongest identifier it has:

1. channel-native id — email `message_id`, X `tweet_id` → `"<channel>:id:<id>"`
2. else the post permalink — LinkedIn/X url → `"<channel>:url:<normalized-url>"`
3. else a fingerprint of author + normalized text → `"<channel>:hash:<sha256>"`

A `UNIQUE` index on `dedup_key` enforces this at the DB layer (race-safe). Re-posting a
duplicate returns the **existing** entry with HTTP `200` and an `X-Entry-Duplicate: true`
header; a newly stored entry returns `201`.

## Classification (LLM agent)

An entry's content can be classified by an LLM agent into one of:
`SPAM · COMPLAINT · APPRECIATION · NEWS · QUERY · FEEDBACK · LEAD · OTHER`, with a
`confidence` (0–1) and a one-sentence `reason`.

- `POST /api/entries/{id}/classify` — run the classifier on the entry; stores and returns the result.
- `GET /api/entries/{id}/classification` — latest stored classification (`404` if none).

Provider: **OpenAI `gpt-4o-mini`** — requires `OPENAI_API_KEY` (no offline fallback). The
test suite mocks the LLM call, so it still runs with no key.

## Auto-reply (LLM agent)

A second agent (`app/responder.py`) drafts a personalized reply for an entry, using the
entry (channel, author, subject, content) plus its latest classification as context. Tone
and length adapt to the channel and detected intent (empathetic for complaints, warm for
appreciation, helpful for queries, …).

- `POST /api/entries/{id}/reply` — synthesize a reply from the entry + its latest classification; stores and returns it.
- `GET /api/entries/{id}/reply` — latest stored reply (`404` if none).
- `POST /api/entries/{id}/reply/draft` `{message}` — save an operator-edited reply body (no posting).
- `POST /api/entries/{id}/reply/post` `{message?}` — publish the reply (optionally edited) on the post's
  native channel via the connector comment service.

**Replies are never posted automatically** — an operator reviews/edits and posts them with one
confirm-gated click from the case page. Posting works on `linkedin` / `x` (needs a post url); the stored
reply carries `posted` / `post_status` / `posted_at` so the UI shows delivery state.

Also OpenAI-backed (`OPENAI_API_KEY` required; `COMPANY_NAME` is used in the sign-off);
tests mock it so the suite runs offline.

## Extraction (LLM agent)

A third agent (`app/extractor.py`) pulls structured policy details out of an entry's text —
used for `COMPLAINT` / `QUERY` / `OTHER` entries in the pipeline:

| field | meaning |
|-------|---------|
| `insured_name` | the insured person |
| `insurer_name` | the insurance company |
| `product` | `Health` / `Motor` / `TwoWheeler` / `Other` |
| `policy_no` | policy number |
| `plan_name` | the insurer's plan name |
| `vehicle_registration_number` | vehicle reg number (Motor / TwoWheeler), if present |

Fields are `null` when the message doesn't state them (the agent is told not to guess).

- `POST /api/entries/{id}/extract` — run extraction; stores and returns the result.
- `GET /api/entries/{id}/extraction` — latest stored extraction (`404` if none).

OpenAI-backed (`OPENAI_API_KEY` required); tests mock it.

## Identity resolution

After extraction, `COMPLAINT` / `QUERY` / `OTHER` entries are matched against booking
reference data (`data/booking_detail.csv`, imported into an indexed SQLite DB). The resolver
(`app/resolver.py`) is **deterministic** — it combines the extracted fields (policy no,
vehicle reg, insured name, insurer, plan, product) with the entry's **author** name, tries
every available signal against the bookings, scores candidates, and reports whether a single
confident match was found plus the candidate list.

Build the bookings DB once from the CSV:

```bash
uv run python -m app.bookings
```

- `POST /api/entries/{id}/resolve` — resolve identity (uses the latest extraction + author); stores and returns it.
- `GET /api/entries/{id}/resolution` — latest identity resolution (`404` if none).
- `POST /api/entries/{id}/resolve/manual` `{lead_id? · policy_no? · registration_number? · insured_name? · product?}`
  — human disambiguation of a `needs_human` case: pick a candidate (its `lead_id`) or type booking
  identifiers we resolve to a lead. Runs RCA on the matched lead, composes the public draft reply, flips the
  case to `rca_complete`, and returns the refreshed case detail.

Output: `identified` (bool), `confidence` (0–1), and `candidates` (each with `customer_id`,
`policy_no`, the matched booking fields, a `score`, and `matched_on`). A unique policy-number
or registration-number match is treated as a confident identification.

In the pipeline the result drives what happens next: **identified** → done (`resolved`);
**not identified, confidence ≤ 0.3** → the responder LLM writes a reply asking for identifying
details (`info_requested`); **not identified, confidence > 0.3** → flagged for human review
(`needs_human`), with the candidate list attached for disambiguation.

## RCA agent (autonomous, grounded)

For an **identified** complaint the pipeline runs the RCA agent (`app/rca.py`) — the core
component. Given the lead, an LLM **tool-calling loop** autonomously decides which background
sources to pull, then produces a grounded root-cause analysis.

- **Sources** (`app/sources.py`): lead-call / email / chat / insurer summaries, open tickets,
  ticket logs. `RCA_DATA_MODE=fixtures` (default, offline — `data/rca_fixtures/`) or `live`
  (real PolicyBazaar APIs via httpx + auth keys).
- **SOP** (`app/sop.py`): the CRT Playbook Excel; `retrieve_sop` returns the rows relevant to
  the issue + insurer.
- **Grounding**: each fetched source gets a stable `source_ref`; the synthesized RCA must cite
  them, and a critic **drops any gap not cited to a fetched source** (no hallucination, only
  evidenced gaps).
- **Output** (`RcaResult`): case summary · event timeline · identified gaps (categorized:
  Follow-up / SOP Adherence / Communication / Process / Product / …) · action items
  (product / process / bd_team / communications) · current standing · root cause · confidence.

When an RCA completes (in the pipeline or via a manual resolve) the responder also composes a
**public-safe draft reply** — it acknowledges and assures escalation but leaks no internal detail (no
root cause, gaps, ticket ids) — stored unposted for an operator to review, edit and post.

Endpoints (model = `OPENAI_RCA_MODEL`, default `gpt-4o-mini`; set a stronger model where your key allows):
- `POST /api/rca` `{lead_id, issue_type?, sub_issue_type?, insurer?, query?}` → `RcaAnalysis`
- `GET /api/rca/{lead_id}` — latest RCA for a lead
- `POST /api/entries/{id}/rca` (uses the entry's resolved `lead_id`) · `GET /api/entries/{id}/rca`

## Pipeline (LangGraph)

`POST /api/pipeline` runs one inbound entry through an orchestrated graph (`app/graph.py`):

```
entry → dedup ─(duplicate)──────────────────────────────→ end   outcome: duplicate
              └─(new)→ classify ─(SPAM / NEWS)───────────→ end   outcome: dropped
                                ├─(APPRECIATION/FEEDBACK/LEAD)→ respond → end   outcome: replied
                                └─(COMPLAINT/QUERY/OTHER)──→ extract → resolve ─(identified)→ rca → end   outcome: rca_complete
                                                                               ├─(not id'd, conf≤0.3)→ ask_details → end   outcome: info_requested
                                                                               └─(not id'd, conf>0.3)→ human → end   outcome: needs_human
```

The request body is the same as `POST /api/entries`. The response reports the `outcome`, the
stored `entry`, and (when reached) the `classification` and `reply`. Nodes reuse the same
services as the on-demand endpoints (`app/services.py`) — the graph is pure orchestration.
Each run also records a graph **trace** and computes a **priority** (see below).

See **[docs/GRAPH.md](docs/GRAPH.md)** for the full node/edge diagram (kept in sync with `app/graph.py`).

## Priority & graph trace

Every pipeline run records two things used by the dashboard:

- **Priority** (`app/priority.py`, deterministic): a 0–100 `priority_score` + `priority_band`
  (`LOW` / `MEDIUM` / `HIGH` / `CRITICAL`) derived from the category, classifier confidence,
  risk keywords in the content (IRDAI, ombudsman, consumer court, fraud, legal action, …), the
  pipeline outcome, and social engagement.
- **Trace** (`app/trace.py`): the ordered list of graph nodes that executed, each with its
  output — written to the `runs` + `trace_events` tables. This is the "what happened on this
  ticket" view.

Category, outcome, score and band are also denormalized onto the `entries` row for fast lists.

## Dashboard & analytics API

Read endpoints that power the UI:

- `GET /api/cases?sort=priority|created&category=&outcome=&channel=&band=&limit=&offset=` —
  the case worklist: every entry with its category, outcome, priority, insurer/product,
  whether identified, and whether it has an RCA.
- `GET /api/entries/{id}/case` — the full case in one call: entry + classification + reply +
  extraction + identity + RCA + the latest run trace + priority.
- `GET /api/entries/{id}/trace` — the latest run's agent-graph trace (each node + its output).
- `GET /api/analytics/summary` — totals and counts by category / outcome / channel / band /
  product / insurer, plus reply-rate, identified-rate, RCA count, and critical/high count.
- `GET /api/analytics/timeseries?days=30` — per-day entry volume (with per-category split).

## Source connector

The app can drive an external **source connector** — standalone Playwright-backed services in
`source_connector/` — to pull social posts in, look up a post's engagement, and reply on-channel.
The main app proxies the three services over HTTP; start them with uv (see
`source_connector/README.md`): collector `:8001`, comment `:8002`, metrics `:8003`. Point the app
at them via `CONNECTOR_*` in `.env` (defaults already match those ports).

- `GET  /api/connectors` — reachability of the collector / metrics / comment services.
- `POST /api/connectors/scrape` — run a scrape in the background; **each scraped post is fed
  through the full pipeline** (so it becomes a triaged case). Returns a `run_id`.
- `GET  /api/connectors/scrape/{run_id}` — live status (collected/ingested + per-post outcomes
  with their case ids). The UI polls this.
- `GET  /api/connectors/lookup?post_url=&platform=` — a post's current like/comment counts.
- `POST /api/connectors/reply` — publish a reply on the post's native channel.

All of this is surfaced from the **Connectors** page in the UI.

## UI

A maximalist operator/leadership dashboard in `ui/` — **React + Vite + TypeScript + Tailwind +
shadcn/ui (Radix) + Recharts + TanStack Query**, with a **light & dark "command-center" theme**
(toggle, persisted). All colors are CSS-variable design tokens (no hard-coded inline styles) and
charts are theme-aware. Sections backed by data the API doesn't serve yet (SLA, sentiment trend,
geo, agent latency, CSAT) are clearly badged **"sample"** and isolated in `src/mock/`.

```bash
cd ui
npm install
npm run dev        # http://localhost:5173 (proxies /api → 127.0.0.1:8000)
```

Navigation: a collapsible sidebar + a glass top bar with a **⌘K command palette** (search cases /
jump to pages), an **at-risk alerts** drawer, and the theme toggle.

Pages:
- **Dashboard** (`/`) — KPI hero (WoW deltas + sparklines + count-up), stacked inbound-volume
  trend, pipeline funnel, live activity feed, priority queue, service levels (SLA/CSAT gauges ·
  sample), sentiment mix, channel mix, and a category × priority **risk heatmap**.
- **Cases** (`/cases`) — data table with faceted filters, quick views (Critical / Needs action /
  Complaints), search, and an SLA column → click through to a case.
- **Case detail** (`/cases/:id`) — tabs (Overview / Agent trace / RCA / Raw): header with a
  priority gauge & SLA clock, a **visual pipeline-flow diagram** of the executed graph path (each
  node's output in a popover), classification / extraction with confidence meters, the full **RCA**,
  engagement, and raw metadata. The reply is **editable and one-click postable** (confirm-gated); an
  unresolved identity offers **pick-a-candidate or enter-details-manually → run RCA**; and an RCA case
  has a **Notify BU POC** action (routes the RCA to the Health/Motor/… point-of-contact).
- **Analytics** (`/analytics`) — tabbed (Volume / Risk / Insurers / Sentiment / Channels): stacked
  trends, risk heatmap, insurer league, product & channel donuts, sentiment trend, radial rate
  gauges; with a date-range selector.
- **AI Agents** (`/agents`) — pipeline performance: throughput, classifier output, per-node
  latency (sample), confidence distributions (sample), and recent runs.
- **Connectors** (`/connectors`) — drive the source connector: service health, run a
  scrape→ingest (live progress + links to the created cases), look up a post's engagement, and
  reply on-channel (gated behind an explicit confirm).

Start the backend first, then POST a few entries through `/api/pipeline` to populate it.

## Test

```bash
uv run pytest -q
```

## Layout

```
app/
  main.py              FastAPI app + lifespan (creates the DB schema)
  config.py            settings (pydantic-settings)
  db.py                sqlite connection + schema
  schemas.py           channel inbound models, Entry, Classification, Reply, PipelineResult
  dedup.py             dedup-key derivation
  repository.py        persistence (entries, classifications, replies)
  classifier.py        LLM agent — classify
  responder.py         LLM agent — personalized reply
  extractor.py         LLM agent — extract policy details
  resolver.py          identity resolution (deterministic match vs bookings)
  bookings.py          booking CSV → indexed SQLite + queries
  sources.py           RCA background sources (fixtures | live HTTP)
  sop.py               CRT Playbook Excel → retrieve_sop
  rca.py               RCA agent — autonomous tool-calling loop + grounding
  services.py          classify/reply/extract/resolve/rca _and_store (shared)
  priority.py          deterministic priority score + band
  trace.py             reconstruct a pipeline run into runs + trace_events
  graph.py             LangGraph pipeline: entry → dedup → classify → route (+ trace/priority)
  routers/
    entries.py         entry intake, classify, reply, extract, resolve, rca, case, trace
    pipeline.py        POST /pipeline
    rca.py             POST /rca, GET /rca/{lead_id}
    cases.py           GET /cases (worklist)
    analytics.py       GET /analytics/summary, /analytics/timeseries
tests/                 pytest suite
ui/                    React + Vite dashboard (shadcn/ui · light+dark · Recharts)
  components.json      shadcn config
  src/
    api/client.ts      TanStack Query hooks (cases, case, trace, analytics, rca, pipeline)
    lib/               cn(), format helpers, stats (WoW), alerts derivation
    mock/              deterministic "sample" data (SLA, sentiment, geo, latency, CSAT)
    components/
      ui/              vendored shadcn primitives (button, card, tabs, command, chart, …)
      badges/stat/bars/viz/common   token-driven domain components (no inline color)
      theme-provider · Sidebar · Topbar · CommandPalette · Layout
    pages/             Dashboard · Cases · CaseDetail · Analytics · Agents
    types.ts           mirrors app/schemas.py
```
