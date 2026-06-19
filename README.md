# Real-time Escalation Agent

Adjudicates social/ORM complaints for an insurance aggregator: instead of *summarising and
redirecting* mentions, it **assigns fault** — a *cited* root cause and a named owner, grounded
in SOPs — and then **tracks the public attention** on each complaint until it is resolved,
surfacing the highest-priority work first.

Complaints enter **one at a time, manually**: an operator logs a social post (URL, author,
content, attachments, engagement). An LLM structures the content; a deterministic **spine**
(triage → identity → regulatory fork) wraps an agentic **RCA core** (orchestrator →
investigator → synthesizer → critic) under a **judgment/governance** layer (composite
confidence, risk tripwire, human-approval gate). A live **tracking** layer then scores each
post's virality, merges reposts of the same issue into **trends**, and computes a composite
**priority** for the worklist.

> No external social APIs are integrated — engagement is entered manually (one or more
> snapshots over time). Everything else is real: the LLM structuring, the adjudication graph,
> the clustering, and the scoring.

## Architecture at a glance

```
manual intake (SocialPost: url, author, content, attachments, engagement)
  → analyze_post     (LLM structures content → topic label + identifiers + sentiment)
  → CanonicalMention (regex hard-key extraction stays the trusted identity feed)
  → triage           (Stage-0 filters + classifier; offline heuristic fallback)
  → identity         (SQLite mock CRM; Tier-1 exact / Tier-2 fuzzy + 2nd-factor gate)
  → regulatory       (grievance_open ⟂ grievance_close, SLA, topology-enforced)
  → RCA loop         (investigator → MCP tools → Evidence; synthesizer cites evidence_ids;
                      critic rejects uncited claims; ≤4 iters, conf ≥ 0.75)
  → judgment         (deterministic SOP adherence → composite confidence → tripwire → route)
  → governance       (auto-post | re-investigate | escalate → HITL interrupt/resume)
  ───────────────────────────────────────────────────────────────────────────────
  tracking (lives on after adjudication, until the case is resolved):
    engagement snapshots → virality (attention + velocity + acceleration, time-decayed)
    repost clustering    → trends (same issue across many handles, merged on label/identifier)
    prioritization       → composite 0–100 score (severity, regulatory, virality, blast
                           radius, influence, sentiment, identity, recency)
```

- **Grounding is deterministic.** SOP adherence (date math: step SLA vs claim/policy timeline)
  finds the first breached `PB-ops` step → that's the root cause. The LLM narrates and critiques;
  it never decides a breach, and every causal claim is checked in code to cite real evidence.
- **Prioritization is researched, not ad-hoc.** Heavy-tailed engagement counts are log-scaled;
  "trending potential" is the velocity (1st derivative) of weighted engagement with an
  acceleration check (2nd derivative); a half-life time-decay (Reddit/HN gravity) fades stale
  attention; the composite priority is a weighted RICE/WSJF-style blend. See `app/prioritization.py`.
- **Repost merging.** The LLM canonicalizes each post into a *topic label*; clustering is then a
  cheap label/identifier join (exact + fuzzy), so the same issue reposted by many handles rolls
  up into one trend with aggregate reach. See `app/clustering.py`.
- **Durable pause/resume.** Both the ask-and-rematch and the human-approval gate use LangGraph
  `interrupt()` + `Command(resume=…)` on a shared checkpointer keyed by `thread_id = case_id`.

## Stack

Python 3.11 · LangGraph · OpenAI (`gpt-4o-mini` triage/intake · `gpt-4o` RCA) · MCP · SQLite ·
FastAPI · Vite + React + TypeScript + Tailwind + Recharts.

Runs **fully offline** without an API key (deterministic stubs + grounded synthesis); set
`OPENAI_API_KEY` to engage the models. Azure OpenAI is a config swap via `OPENAI_BASE_URL`.

## Setup

```bash
# Backend
uv sync
cp .env.example .env            # optional: add OPENAI_API_KEY (works without it)
uv run python tasks.py seed     # generate the mock CRM (identity.db)

# Frontend
cd ui && npm install
```

## Run

```bash
# 1) Backend API (single worker — required: shared in-process checkpointer for HITL resume)
uv run python tasks.py api            # → http://127.0.0.1:8000

# 2) Frontend (proxies /api → 8000)
cd ui && npm run dev                  # → http://127.0.0.1:5173
```

In the UI, click **New complaint**, paste a social post + its engagement, and the agent
structures, adjudicates and starts tracking it. Then explore:

- **Worklist** — priority-ranked cases with virality + trending indicators
- **Trends** — reposts of the same issue merged into clusters, ranked by aggregate attention
- **Case** — the social post, an engagement timeline (add more snapshots over time), and the
  full cited adjudication + agent trace
- **Reviewer** — the HITL approval gate · **Analytics** — live desk metrics

Other commands:

```bash
uv run python tasks.py smoke    # push a few posts through the real pipeline (offline)
uv run python tasks.py eval     # golden-set scorecard through the real graph
uv run python tasks.py mcp      # run the MCP server standalone (stdio)
uv run pytest -q                # test suite
```

## API (production ingress)

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/complaints` | create a case from one `SocialPost` (LLM structures it) |
| `POST` | `/api/case/{id}/engagement` | append an engagement snapshot |
| `GET`  | `/api/case/{id}/engagement` | engagement time series + current trend metrics |
| `GET`  | `/api/queue?sort=priority` | priority-ranked worklist |
| `GET`  | `/api/trends` · `/api/trends/{id}` | repost clusters (trends) and their members |
| `GET`  | `/api/case/{id}` | full case packet (post, snapshots, cluster, verdict, trace) |
| `GET`  | `/api/review/{id}` · `POST` | HITL paused packet / decision |
| `GET`  | `/api/analytics/*` | live summary, priority distribution, issues, routing, owners |

## Layout

```
app/      config, schemas, state, graph (LangGraph), service
  spine/  ingest (social_intake), extract_ids, triage, identity, regulatory
  core/   orchestrator, investigator, synthesizer, critic, draft
  judgment/ adherence, feasibility, confidence, tripwire, routing
  prioritization.py  virality + composite priority scoring
  clustering.py      repost/duplicate detection → trends
  tracking.py        engagement snapshots, cluster + metric recomputation
  mcp_client/ session, tools   ·   trace/ events, store (SQLite read-model + analytics)
  api/    FastAPI main + routers (intake, queue, case, review, trends, analytics, ops)
  llm/    OpenAI client + structured-output wrapper
mcp_server/  server (FastMCP) + services (SQLite-backed tools)
sop/      taxonomy.yaml + 6 Health SOP YAMLs + loader
data/gen/ gen_identity   ·   evals/ golden.jsonl, run_eval, judge   ·   ui/ React SPA
```

## Notes / boundaries (honest constraints)

- **No social-API integration** — engagement is entered manually (one snapshot at intake, more
  added over time). Virality scoring is designed for sparse snapshots (it handles the
  single-snapshot cold-start by implying velocity from total/age).
- The systems of record (policy/claim/comms) are **mocked in SQLite**; production swaps the
  readers for HTTP adapters behind identical signatures (the RCA tools are stubbed today).
- Identity resolution is mock CRM data; silent auto-resolution requires an exact hard-key hit,
  otherwise the agent asks for a second factor before any PII read.
- Run the API with **one worker** (`--workers 1`): HITL resume relies on the in-process
  MemorySaver; the production swap is `SqliteSaver`/`PostgresSaver`.
