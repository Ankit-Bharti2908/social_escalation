# Agent Stages — Inputs & Outputs

How a single mention travels through the adjudication graph, stage by stage. Each
stage is a LangGraph **node** in `app/graph.py`; they share one mutable
`AgentState` (`app/state.py`). A node *reads* some state keys and *returns a
partial update* that gets merged back in. Most nodes also `emit(...)` a trace
event and `_touch(...)` the case row in `trace.db`.

> **Convention below.** "In" = state keys the stage reads. "Out" = keys it
> writes back to `AgentState`. "Side effects" = trace event + case-row columns +
> any external calls. Routing = which node runs next.

```
START
  └─ triage ──workable?──▶ identity ──needs id?──▶ ask_identifier ▶ rematch ──verified?──▶ regulatory
       │ no                   │ no                                       │ no                  │
       ▼                      ▼                                          ▼          grievance?─┤
    dismiss(END)         regulatory                                  dismiss(END)             │ yes
                                                                                   grievance_open
                                                                                          │
   ┌──────────────────────  RCA core (bounded loop)  ─────────────────────────────────────┘
   ▼
 orchestrator ▶ investigator ▶ synthesizer ▶ critic ──grounded & confident?──▶ judgment
        ▲                                        │ no, budget left                  │
        └────────────────────────────────────────┘                   route ────────┤
                                                          auto_post │ re_investigate │ escalate
                                                              ▼            ▲              ▼
                                                            draft ─────────┘            hitl (human)
                                                              │                           │
                                                              ▼                    approve/edit│reject
                                                             post ◀────────────────────┘     │
                                                              │                            close(END*)
                                                       grievance? ▶ grievance_close ▶ END
```

`*` Both `post` and `close` reconcile an open grievance via `grievance_close` before END.

---

## Phase 0 — Ingestion (before the graph)

**Where:** `app/spine/ingest/social_intake.py`, invoked by `POST /api/complaints`.

| | |
|---|---|
| **In** | Raw `SocialPost` (post_url, platform, author, content, engagement, …) |
| **Out** | A `CanonicalMention` + deterministic `case_id` = `{platform}-sp-{sha1(post_url)[:12]}` |
| **Work** | LLM `analyze_post` structures freeform text → topic label, keywords, summary, sentiment hint, extracted identifiers (claim/policy/phone/email/IRDAI tags). Offline: `_stub_analysis`. Clusters reposts by topic + shared identifier (exact + fuzzy). |

The graph is then invoked with `{mention, case_id}` as its initial state.

---

## Phase 1 — Deterministic spine

### 1. `triage` — workability gate
`app/spine/triage.py`

| | |
|---|---|
| **In** | `mention` |
| **Out** | `triage` (full result dict), `product`, `issue_type`, `sub_issue_type` |
| **Work** | **Stage 0** deterministic filters drop obvious noise (empty, emoji-only, marketing, news) with a logged `dismissal_reason` *before any model spend*. **Stage 1** survivors go to the gpt-4o-mini classifier → `workable`, `product`, `issue_type`, `sub_issue_type`, `sentiment`, `severity` (1–5), `rationale`. Offline: keyword heuristic. |
| **Side effects** | Trace `decision`; case row → `status` (`triaged`/`dismissed`), `workable`, taxonomy fields, `sentiment`, `severity`, display fields |
| **Routes** | `workable → identity`, else `→ dismiss` |

### `dismiss` — terminal for non-workable
Marks `status=dismissed`, ends. (Priority is later forced to 0 for dismissed cases.)

### 2. `identity` — resolve customer (PII gate)
`app/spine/identity.py`

| | |
|---|---|
| **In** | `mention` |
| **Out** | `identity` (`tier`, `customer_id`, `verified`, `candidates`, `needs_request`, `second_factor_kind`) |
| **Work** | **Tier 1** exact hard-key lookup (claim/policy/ticket/email/phone) → resolved **and** verified. **Tier 2** rapidfuzz name/handle match → candidates, but **never** verified on a fuzzy hit alone (structural PII gate). 0 or many candidates → must ask. |
| **Side effects** | Trace `decision`; case row → `identity_tier` |
| **Routes** | `needs_request → ask_identifier`, else `→ regulatory` |

### 3. `ask_identifier` → `rematch` — durable ask-and-verify
`app/graph.py` + `identity.rematch`

| | |
|---|---|
| **In** | `identity` (kind + candidates) |
| **`ask_identifier`** | Emits an `interrupt` packet requesting a second factor; sets `status=awaiting_identifier`; **pauses durably** until `Command(resume={...})`. Returns `identifier_reply`. |
| **`rematch` In** | `mention`, `identifier_reply`, prior `candidates` |
| **`rematch` Out** | New `identity`. A supplied hard identifier → Tier-1 verified; a second factor matched against a candidate → Tier-2 verified; otherwise still unresolved. |
| **Routes (after rematch)** | verified `customer_id` → `regulatory`, else `→ dismiss` |

### 4. `regulatory` — grievance fork
`app/spine/regulatory.py`

| | |
|---|---|
| **In** | `mention`, `issue_type`, `sub_issue_type` |
| **Out** | `is_grievance` (bool) |
| **Work** | True if `claim_denial` / `grievance_repudiation` / regulator identifier / "irdai"/"ombudsman"/"repudiat"/"wrongful" in text. |
| **Routes** | grievance → `grievance_open`, else `→ orchestrator` |

### `grievance_open`
Out: `grievance_id` (`GRV-{case_id}`), `is_grievance=True`; case row `status=grievance_open`, 15-day SLA. Always → `orchestrator`. (Symmetric `grievance_close` runs before END.)

---

## Phase 2 — Agentic RCA core (bounded loop)

A self-correcting loop: **orchestrator → investigator → synthesizer → critic**,
which either exits to `judgment` or loops back. Bounded by
`settings.max_investigation_iters`.

### 5. `orchestrator` — plan the next step
`app/core/orchestrator.py`

| | |
|---|---|
| **In** | `sop` (present after first pass?), `gaps` |
| **Out** | `{}` on first pass; `{gaps}` on a critic-driven re-entry |
| **Work** | Deterministic for this PoC: the SOP declares exactly which fields are needed, so first pass = "gather standard evidence set"; re-entry = record gaps to chase. Never writes the public reply. |
| **Side effects** | Trace `decision` with plan summary; `status=investigating` |
| **Routes** | always → `investigator` |

### 6. `investigator` — gather evidence (MCP tools)
`app/core/investigator.py`

| | |
|---|---|
| **In** | `mention`, `identity` (customer_id), `product`, `issue_type`, `sub_issue_type` |
| **Out** | `evidence` (appended via `operator.add`), `sop`, `facts` (merged claim+policy), `adherence` |
| **Work** | Read-only MCP calls: `get_claim`, `get_policy`, `retrieve_sop` (keyed on the policy's *actual* product, not the text guess), `search_tickets`, `get_comms`. Every returned fact is wrapped as a citable `Evidence` object. Then computes the deterministic **adherence report** (pure function of facts vs SOP). |
| **Side effects** | Trace `tool_result` listing new evidence_ids |
| **Routes** | always → `synthesizer` |

### 7. `synthesizer` — produce the cited verdict
`app/core/synthesizer.py`

| | |
|---|---|
| **In** | `adherence`, `evidence`, `case_id`, `is_grievance` |
| **Out** | `verdict` (`root_cause`, `causal_chain[]` with `cites`, `fault`, `proposed_owner`, `status`) |
| **Work** | **Deterministic verdict** is always derived from the first breached SOP step (fault = that step's actor). If OpenAI is available it may rewrite the narrative — but every cite is filtered to evidence_ids that actually exist, and an ungrounded LLM result falls back to the deterministic verdict. *The model can improve wording; it can never introduce an uncited claim.* |
| **Side effects** | Trace `decision` (fault + claim count + cited evidence) |
| **Routes** | always → `critic` |

### 8. `critic` — adversarial grounding wall
`app/core/critic.py`

| | |
|---|---|
| **In** | `verdict`, `evidence`, `adherence`, `identity` |
| **Out** | `review` (`grounded`, `confidence`, `components`, `gaps`, `rejected_claims`), updated `verdict`, `confidence`, incremented `iter` |
| **Work** | Strips any causal claim whose cites don't exist in accumulated evidence. `grounded = has a surviving claim AND a fault`. Computes composite `confidence` (see below). Ungrounded → `status=INCONCLUSIVE`. |
| **Side effects** | Trace `iteration` (grounded, confidence, rejected count) |
| **Routes** | grounded **and** `confidence ≥ confidence_threshold` → `judgment`; else if `iter ≥ max_iters` → `judgment` (will escalate); else → `orchestrator` (loop) |

**Composite confidence** (`app/judgment/confidence.py`): `0.45·SOP-certainty +
0.25·evidence-completeness + 0.15·identity-certainty + 0.15·LLM`. The LLM's own
self-confidence is **capped at 15%** — it does not get to mark its own homework.

---

## Phase 3 — Judgment

### 9. `judgment` — feasibility + tripwire + route
`app/graph.py` + `app/judgment/{feasibility,tripwire,routing}.py`

| | |
|---|---|
| **In** | `facts`, `issue_type`, `verdict`, `review`, `confidence`, `mention`, `identity`, `is_grievance`, `iter` |
| **Out** | `feasibility`, `tripwire`, `route` (`auto_post`/`re_investigate`/`escalate`), `posture`, updated `verdict` (possibly reassigned fault + confidence) |

Three sub-checks compose this stage:

- **Feasibility** (`feasibility.py`): is the customer's demand actually in-policy? A
  denial for an *excluded* condition isn't a PB breach (`fault_hint=external`); a
  denial citing a waiting period that's already served or a disclosed PED is a
  *wrongful* denial (`fault_hint=insurer`). On denial cases this hint can reassign
  `verdict.fault` and `proposed_owner`. Output: `in_policy` (true/false/null).
- **Tripwire** (`tripwire.py`): asymmetric override **toward escalation**
  regardless of confidence. Trips on regulated grievance, named regulator, tagged
  partner insurer, public high-reach, insurer fault, unverified identity, or
  inconclusive feasibility. Output: `{escalate, reasons[]}`.
- **Routing** (`routing.py`): `tripwire OR not grounded → escalate`; else
  `conf ≥ threshold → auto_post`; `conf ≥ 0.5 → re_investigate` (unless the iter
  budget is spent → escalate); else `escalate`. Also sets channel **posture**.

| **Side effects** | Trace `decision` (route, conf, tripwire reasons, in_policy); case row → `route`, `confidence`, `fault`, `proposed_owner` |
| **Routes** | `auto_post → draft`, `re_investigate → orchestrator`, `escalate → hitl` |

---

## Phase 4 — Governance

### 10a. `draft` — compose public reply (auto-post path)
`app/core/draft.py`

| | |
|---|---|
| **In** | `verdict` (root_cause, owner), `route`, `mention.source` |
| **Out** | `draft`, `verdict.draft_reply` |
| **Work** | Deterministic empathetic template, optionally rewritten by OpenAI (≤60 words, no invented facts, no liability). |
| **Routes** | → `post` |

### 10b. `hitl` — human-in-the-loop gate (escalate path)
`app/graph.py` + `regulatory.build_hitl_packet` / `apply_decision`

| | |
|---|---|
| **In** | full state → `build_hitl_packet` (mention, identity, verdict, evidence, confidence, tripwire, feasibility, draft, route, grievance) |
| **Out** | updated `verdict` (with reviewer edits), `review_decision` (`approve`/`edit`/`reject`), `draft` |
| **Work** | Builds the reviewer packet, drafts a *suggested* reply, sets `status=awaiting_review`, **pauses durably** on `interrupt(packet)` until `Command(resume={action, edits})`. Served by `GET/POST /api/review/{id}`. |
| **Routes** | `reject → close`, else `→ post` |

### 11. `post` — publish / route to owner
| | |
|---|---|
| **Out** | `verdict.status` = `POSTED` (auto) or `APPROVED` (human); case row `status` = `auto_posted` / `human_approved` |

### `close` — reviewer rejected
`verdict.status=REJECTED`; case row `status=rejected`.

### `grievance_close` — SLA reconciliation
Runs after `post`/`close` **only if** `is_grievance`; reconciles the grievance SLA, `status=grievance_closed`, → END. Guarantees every opened grievance converges (topological invariant).

---

## State keys at a glance (`app/state.py`)

| Group | Keys | Written by |
|---|---|---|
| Ingestion/triage | `mention`, `case_id`, `triage`, `product`, `issue_type`, `sub_issue_type` | intake, `triage` |
| Identity | `identity`, `requested_identifier_kind`, `identifier_reply` | `identity`, `ask_identifier`, `rematch` |
| RCA core | `evidence` (accumulates), `sop`, `facts`, `gaps`, `verdict`, `review`, `iter` | investigator, synthesizer, critic |
| Judgment | `adherence`, `feasibility`, `confidence`, `tripwire`, `route`, `posture` | investigator, judgment |
| Governance | `is_grievance`, `grievance_id`, `draft`, `review_decision` | regulatory, draft, hitl |

> **Durability note.** The two `interrupt()` pauses (`ask_identifier`, `hitl`)
> checkpoint on an in-process `MemorySaver` keyed by `thread_id=case_id`. This
> requires a single uvicorn worker; restarting the backend clears in-memory
> checkpoints (paused cases can't be *resumed*), though all case rows in
> `trace.db` persist.
