# Real-time Escalation Agent — Implementation Spec

**Team Friday** · Hackathon 4.0 · v0.1
**Authors:** Ankit Bharti, Pooja Sharma
**Scope of this doc:** Engineering spec for the 26-hour build. Documents the full target architecture; every component is tagged `BUILD` (ships in the PoC), `MOCK` (faked with fixtures for the demo), or `DEFER` (post-hackathon). Internal systems of record are mocked — see §3.1 for why.

---

## 0. The one sentence

> The existing stack **summarises and redirects** 20,476 social mentions a fortnight with four people. We **adjudicate** the ~3.6% that carry a real complaint — grounding a *cited* root cause and a named owner against SOPs — so escalation volume trends down instead of being re-acknowledged across channels.

Everything below serves that distinction. A faster help desk summarises. This system assigns fault. That is the only reason the human-approval gate, the critic loop, and the evidence-grounding model exist.

---

## 1. Problem & evidence baseline

### 1.1 The problem (from the nomination)
Frustrated customers escalate the *same* unresolved complaint across email-to-leadership, app-store reviews, LinkedIn, Twitter. A different team manually handles each one — reconstructing history across booking/ticketing/call systems, inferring root cause, deciding ownership, drafting a reply. Result: slow response, heavy manpower, duplicated effort on one customer, and zero leadership visibility into *why* escalations recur.

### 1.2 What the data actually says (01–15 Jun 2026, n = 20,476)
These are not slideware numbers; they are the design parameters for the spine.

| Signal | Value | Design consequence |
|---|---|---|
| Total mentions / 15 days | 20,476 (~1,365/day) | Triage must be cheap and deterministic before any model spend. |
| **Non-workable noise** | **91.8%** (18,788) | Spine auto-dismisses ~92% pre-LLM. |
| **Workable** | **8.2%** (1,680) | Only this slice enters the agentic path. |
| **Negative + workable (RCA load)** | **3.6%** (731) | The adjudication target. |
| Closers | 4 people, ~331 closes/person/day | The manpower ROI denominator. |
| Channel inversion | FB 1.3% workable vs App 90%, Twitter 41% | Triage must be **intelligent, not proportional**. |
| First-reply pattern | 39% "thanks", 12% "please email us", 12% no reply | Today's resolution is deflection; we close the loop. |
| Workable items with a product tag today | ~25% | Existing classifier is shallow; deep tagging is net-new value. |
| Close TAT (workable) | median 2.3h, **mean 50.8h, P90 171h** | A long tail of complaints sits 7+ days unowned. |
| Jun 13 negative spike | 426 (3× baseline) | Anomaly/incident detection is real and demoable (`DEFER`/stretch). |

### 1.3 Identity resolvability of the 731 (drives §4.3)
Of the RCA slice, how much can we resolve to a customer/case **from what they posted**:

| Tier | Count | % | Action |
|---|---|---|---|
| **A · Hard key** (policy/claim/PB-ticket/ref/member/application, phone, email, vehicle reg) | 219 | **30.0%** | Deterministic resolve → full case context. |
| — of which **exact case ID** | 48 | 6.6% | Pull the precise policy/claim. Gold. |
| — of which **person-level** (phone/email) | 180 | 24.6% | Resolve customer, then disambiguate case. |
| **B · Fuzzy** (handle / name only) | 422 | 57.7% | Narrow candidates → **must verify before PII**. |
| **C · None** (pure emotion / not a customer) | 90 | 12.3% | Request identifier, or dismiss. |

Channel matters: Twitter hits a **52% hard-ID rate** (escalators paste numbers); app-store and Google reviews are ~0% hard-ID (display name only). **Silent auto-resolution is ~30%, not 100% — and that's the design, not a defect** (see §4.3, the ask-and-rematch sub-flow).

### 1.4 PoC scope
- **One product line: Health.** Cleanest SOPs (claims intimation, cashless, reimbursement, refund/cancellation, issuance TAT) and a meaningful share of negative-workable volume.
- **Channels in the demo:** Twitter + Mobile-App reviews (highest signal density; covers both the resolvable and the must-ask postures).
- **Out of scope for the PoC:** live ingestion connectors, the full Customer-360 graph at scale, multilingual beyond detection+English handling, the 50K-call analytics workstream.

---

## 2. Architecture: bounded autonomy

A **deterministic spine** (triage, identity, regulatory fork, dispatch) wraps an **autonomous agentic core** (investigate → synthesize → critique). Determinism handles the parts that must be auditable and cheap; autonomy handles the part that genuinely requires reasoning over mixed structured/unstructured evidence.

```mermaid
flowchart TB
  subgraph SPINE["Deterministic Spine  (auditable, cheap, no free-form LLM control flow)"]
    ING["Ingestion + Normalization<br/>(BUILD: replay export)"] --> TRI["Triage / Workability Gate<br/>(BUILD)"]
    TRI -->|"non-workable ~92%"| DISMISS["Auto-dismiss + log"]
    TRI -->|"workable"| IDR["Identity Resolution<br/>3-tier + verify gate (BUILD)"]
    IDR --> REG{"Genuine grievance?"}
    REG -->|"yes"| GOPEN["grievance_open<br/>(BUILD)"]
    REG -->|"no"| CORE
    GOPEN --> CORE
  end
  subgraph CORE["Agentic RCA Core  (bounded autonomy)"]
    ORCH["Orchestrator<br/>(BUILD)"] --> INV["Investigator<br/>gathers evidence (BUILD)"]
    INV --> SYN["Synthesizer<br/>cited causal claims (BUILD)"]
    SYN --> CRI["Critic<br/>gap-driven grounding (BUILD)"]
    CRI -->|"gaps / conf < 0.75 / iters < 4"| ORCH
    CRI -->|"grounded"| JUDGE
  end
  subgraph GOV["Judgment + Governance"]
    JUDGE["Judgment Layer<br/>composite conf + risk tripwire (BUILD)"]
    JUDGE -->|"auto-post ~70%"| DRAFT["Draft response (BUILD)"]
    JUDGE -->|"re-investigate"| ORCH
    JUDGE -->|"escalate ~30%"| HITL["Human approval gate<br/>interrupt() (BUILD)"]
    DRAFT --> POST["Post / route to owning BU"]
    HITL --> POST
  end
  CORE --> GOV
  POST --> GCLOSE{"On grievance path?"}
  GCLOSE -->|"yes"| GREC["grievance_close<br/>SLA reconciliation (BUILD)"]
  GCLOSE -->|"no"| END(("END"))
  GREC --> END
```

**Invariants the graph enforces (these are the governance story):**
1. No workable item reaches the public without passing the judgment layer.
2. Every causal claim in a verdict cites at least one normalized evidence ID. Uncited claims are rejected by the critic, not posted.
3. Every grievance path opened by `grievance_open` converges through `grievance_close` (SLA reconciliation) before `END`. No grievance leaks out unreconciled.
4. Raw LLM self-confidence is capped at ≤15% of the composite confidence. The model does not get to mark its own homework.

### Why this can't be a rule-set (the AI-dependency argument)
Four walls a deterministic/keyword system cannot clear, each backed by §1 data:
1. **Cross-channel semantic dedup** — same customer, different words, different platforms; no shared identity key (Unique Contact ID is 0% populated).
2. **Reasoning over mixed structured + unstructured evidence** — a free-text rant + a claim timeline + an SOP clause must be reconciled into a fault assignment.
3. **Self-verification** — the critic loop rejects ungrounded conclusions; a rule-set has no notion of "I'm not sure, dig more."
4. **Open-ended routing to an owner** — mapping a novel complaint to the team/product that broke an SOP step, not to a fixed keyword bucket.

---

## 3. The deterministic spine

### 3.1 Ingestion & normalization — `BUILD`
**Target:** one pipeline ingests every source and emits a canonical schema, so the same backend serves all channels.
**PoC:** replay the Excel export as a bounded stream (a generator yielding rows in `Ticket Created Time` order) into the same normalization function the real connectors would call. This keeps the normalizer real even though ingestion is mocked.

> Honest note: this export is the *acknowledgement layer*. It contains the public mention and the templated reply, **not** the booking/claim/call history needed for RCA. That history lives in PB's systems of record, which we **mock** (§7). The PoC therefore proves triage, identity, routing, and the *shape* of grounded RCA against realistic fixtures; wiring the real systems is a one-adapter change post-hackathon.

Normalization maps each source's fields onto `CanonicalMention` (§6.1). Source-specific quirks handled: casing collisions in profile names (`Policybazaar` vs `policybazaar`), placeholder author names (`Facebook User`, `Private` → flagged `is_placeholder=True`), and the structured `Contact Number` lifted into `extracted_identifiers` when present and valid.

### 3.2 Triage / workability gate — `BUILD`
**Job:** kill ~92% of noise before any expensive model call, and deep-tag the survivors.

Two-stage, cheapest-first:
- **Stage 0 — deterministic filters.** Drop placeholder-only marketing/news (link + promo keywords), pure-emoji/sticker, and known-spam patterns. Cheap, auditable, ~free.
- **Stage 1 — workability + deep classification.** A small/fast model (Haiku-class, or local on the RTX 4070) returns `{workable: bool, product: enum, issue_type: enum, sentiment: enum, severity: 1-5}`. The platform's existing `Workable -> …` label is used as **weak supervision** to validate this classifier — we don't trust it as ground truth (it leaves ~75% of workable items with no product tag; deep tagging is our value-add).

`severity` is net-new — the source `Severity`/`System Severity` fields are entirely empty, so there is no incumbent priority signal to beat.

Output: `workable` items proceed; everything else is dismissed with a logged reason (so the dismissal is itself auditable for leadership analytics).

### 3.3 Identity resolution — `BUILD` (detailed in §4.3)
Three-tier ladder (deterministic → fuzzy → vector) feeding a Customer-360 identity graph. This is large enough to warrant its own section.

### 3.4 Regulatory fork — `BUILD`
A symmetric pair of nodes guarantees grievance integrity:
- **`grievance_open`** (front node): if triage flags a genuine regulated grievance (e.g., claim repudiation, IRDAI-tagged, ombudsman language), open a tracked grievance record with an SLA clock *before* the agentic core runs.
- **`grievance_close`** (tail node): every opened grievance must pass here for SLA reconciliation before `END`. Enforced by graph topology (invariant 3), not by hoping the LLM remembers.

Channel signal feeds this: Twitter complaints that tag insurers/`@IRDAIOfficial` are high-probability regulated grievances and high public-reputational risk.

### 3.5 Dispatch / routing — `BUILD`
After a verdict, route the case to the owning BU. Ownership is derived from *which SOP step broke* (§5), not from a keyword. Routing target is part of the verdict and is human-reviewable when confidence is mid or the path is regulated.

---

## 4. The agentic RCA core

Pattern: **orchestrator-workers** + **evaluator-optimizer**. The orchestrator decomposes the case; the investigator/synthesizer are workers; the critic is the evaluator that drives the optimization loop.

### 4.1 Loop control — `BUILD`
```
state.iter = 0
while True:
    plan      = orchestrator(state)          # what's still unknown?
    evidence  = investigator(plan, tools)    # gather; each item gets a normalized evidence_id
    state.evidence += evidence
    verdict   = synthesizer(state.evidence)  # causal claims, each citing evidence_id(s)
    review    = critic(verdict, state.evidence)
    state.iter += 1
    if review.grounded and review.confidence >= CONFIDENCE_THRESHOLD:  # 0.75
        break
    if state.iter >= MAX_INVESTIGATION_ITERS:                          # 4
        verdict.status = "INCONCLUSIVE"; break
    state.gaps = review.gaps   # critic tells the orchestrator exactly what to chase next
return verdict
```

### 4.2 The four agents

**Orchestrator** — reads the case + current evidence + open gaps, decides the next investigative step (or declares done). It never writes the public reply; it only directs.

**Investigator** — executes read-only tool calls (§7) to gather evidence: policy terms, claim timeline, prior tickets, comms log, SOP chunks. **Every returned fact is wrapped as an `Evidence` object with a stable `evidence_id`** (e.g., `EV-claim-3021434-status`). This ID is the currency of grounding.

**Synthesizer** — produces `CausalClaim`s. Each claim *must* reference one or more `evidence_id`s. Example: "Claim intimation form not sent to insurer within SLA" → cites `EV-claim-…-intimation_date` and `EV-sop-health-claims-step3`. It assembles claims into a `RCAVerdict` with a fault assignment (team/product) and a proposed owner.

**Critic** — gap-driven, the hardest and most important agent. It does **not** rephrase the synthesizer; it adversarially checks:
- Does every causal claim cite real evidence that actually supports it? (Reject hallucinated or weakly-supported claims.)
- Is the fault assignment entailed by an SOP-adherence finding, or is it a guess?
- What's missing to raise confidence? → emits `gaps` for the orchestrator.

The critic returns `{grounded: bool, confidence: float, gaps: [...], rejected_claims: [...]}`. This is the self-verification wall (§2, wall 3).

### 4.3 Identity resolution — the ask-and-rematch design — `BUILD`

The §1.3 numbers force an honest design: **resolve the ~30% silently; for the rest, automate the *request* and the *rematch*, not a fake silent resolution.**

```mermaid
flowchart LR
  M["workable mention"] --> T1{"Tier 1<br/>deterministic key?<br/>policy/claim/PB-id/phone/email"}
  T1 -->|"yes (~30%)"| RES["RESOLVED<br/>→ pull case context → RCA"]
  T1 -->|"no"| T2{"Tier 2<br/>fuzzy: handle/name<br/>match in CRM?"}
  T2 -->|"unique + 2nd-factor verified"| RES
  T2 -->|"0 or many candidates (~58%)"| ASK
  T2 -->|"no match"| T3{"Tier 3<br/>vector: semantic match<br/>to recent cases (DEFER)"}
  T3 -->|"high-sim candidate"| ASK
  T3 -->|"none (~12%)"| ASK
  ASK["AUTO-REQUEST identifier<br/>(structured ask: registered phone / policy no.)"] --> WAIT["await customer reply"]
  WAIT --> REMATCH["rematch on reply → RESOLVED"]
```

**Tiers:**
- **Tier 1 — deterministic.** Exact key → exact record. High confidence, no human. ~30% of the RCA slice.
- **Tier 2 — fuzzy.** Handle/name candidate match. **Never pulls PII on a fuzzy match alone** — a unique candidate must be confirmed by a second factor (last-4 of policy, DOB, registered phone) before any customer record is read. Common-name collisions (multiple "Sanjay Kumar"s in the data) make this a hard safety requirement, not a nicety.
- **Tier 3 — vector.** `DEFER` for the hackathon. Semantic match of the complaint to recently-active cases. Per the established principle: **start without vectors, instrument for the trigger** (candidate-set quality, dedup miss-rate), add only when thresholds are hit.

**The ask-and-rematch sub-flow is the automation win for the unresolvable ~70%.** Today the team types "please email us with your registered details" (12% of all replies) into a dead end. The agent instead issues a *structured* identifier request, then **auto-rematches the moment the reply arrives** and resumes RCA — closing the loop with no human touch. This reframes the deflection: for app reviews and anonymous comments, asking is the *only* rational first step, and we automate the ask + the downstream match.

**Customer-360 graph (`MOCK` for PoC):** resolved identities and their cross-channel mentions feed an identity graph (KùzuDB embedded). For the demo this is a small seeded graph; the dedup story is shown on a curated cross-channel example rather than claimed as a measured accuracy number on this keyless export (be upfront about that with judges).

---

## 5. SOP grounding — the make-or-break engineering problem

Graph plumbing and agent scaffolding are not the risk. **SOP retrieval quality and adherence-check reliability are.** This section gets disproportionate attention on purpose.

### 5.1 Corpus — `BUILD` (Health only)
Author 5–8 realistic Health SOPs as structured documents: **Claims intimation**, **Cashless authorization**, **Reimbursement**, **Refund/Cancellation**, **Policy issuance TAT**, **Grievance/escalation handling**. Each SOP is a sequence of **steps**, each step carrying machine-checkable metadata.

### 5.2 Chunking — structure-aware, not blind splitting
Chunk **by SOP step/clause**, never by fixed token windows. Each chunk:
```json
{
  "sop_id": "health-claims-intimation",
  "step_id": "step-3",
  "product": "health",
  "applies_to": ["reimbursement","cashless"],
  "actor": "PB-ops",
  "action": "Forward claim-intimation form to insurer",
  "sla_hours": 48,
  "precondition": "documents_complete == true",
  "text": "..."
}
```
This metadata is what makes adherence *checkable* rather than vibes-based.

### 5.3 Retrieval
Hybrid: BM25 (exact step/term hits) + dense embedding (semantic), **filtered by `product`** so Health SOPs don't bleed into Motor cases. Retrieval is triggered by the orchestrator once `issue_type` is known.

### 5.4 Adherence check — the core grounding mechanism
For the case's issue, retrieve the relevant SOP. For each step:
1. Investigator gathers the corresponding **evidence** from systems of record (e.g., `intimation_date`, `docs_received_date`, `insurer_ack_date`).
2. Critic evaluates the step's **SLA/precondition** against that evidence: met / breached / not-applicable.
3. The **first breached step with PB as `actor`** becomes the root cause; its owner becomes the routing target.

A causal claim is only valid if it cites both the SOP step chunk *and* the system evidence that proves the breach. This is precisely what makes the output an **adjudication** (fault grounded in SOP + evidence) rather than a **summary** (a restatement of the complaint).

### 5.5 Feasibility grounding
Before assigning fault to PB, check the customer's demand against policy terms: is the claimed coverage actually in-policy? (e.g., a denied claim for an explicitly excluded condition is *not* a PB SOP breach.) This prevents the agent from siding with every angry customer — it adjudicates, including against the customer when the policy says so.

---

## 6. Data model

### 6.1 Pydantic schemas — `BUILD`
```python
from pydantic import BaseModel, Field
from enum import Enum
from datetime import datetime

class Product(str, Enum):
    HEALTH="health"; MOTOR="motor"; TERM="term"; INVEST="invest"; TRAVEL="travel"; UNKNOWN="unknown"

class IssueType(str, Enum):
    CLAIM_DELAY="claim_delay"; CLAIM_DENIAL="claim_denial"; REFUND="refund"
    ISSUANCE="issuance"; CASHLESS="cashless"; MIS_SELLING="mis_selling"; OTHER="other"

class ExtractedIdentifier(BaseModel):
    kind: str            # "policy" | "claim" | "pb_ticket" | "phone" | "email" | "vehicle" | "member" | "ref"
    value: str
    confidence: float

class CanonicalMention(BaseModel):
    mention_id: str
    source: str          # "twitter" | "mobile_app" | ...
    sub_source: str
    author_handle: str | None
    is_placeholder: bool = False
    text: str
    lang: str = "en"
    created_at: datetime
    sentiment: str
    extracted_identifiers: list[ExtractedIdentifier] = []
    raw: dict = {}

class IdentityResolution(BaseModel):
    tier: int                       # 1 deterministic | 2 fuzzy | 3 vector | 0 unresolved
    customer_id: str | None
    verified: bool = False          # 2nd-factor confirmed (gate before PII)
    candidates: list[str] = []
    needs_request: bool = False     # triggers ask-and-rematch

class Evidence(BaseModel):
    evidence_id: str                # stable, citable: "EV-claim-3021434-intimation_date"
    source_system: str              # "claim_service" | "sop_store" | ...
    field: str
    value: str
    fetched_at: datetime

class CausalClaim(BaseModel):
    statement: str
    cites: list[str]                # evidence_ids — REQUIRED, non-empty or critic rejects
    sop_step: str | None            # the breached step, if any

class RCAVerdict(BaseModel):
    case_id: str
    root_cause: str
    causal_chain: list[CausalClaim]
    fault: str                      # owning team/product, or "customer" / "insurer" / "external"
    proposed_owner: str
    confidence: float
    status: str = "DRAFT"           # DRAFT | INCONCLUSIVE | APPROVED | POSTED
    is_grievance: bool = False
```

### 6.2 LangGraph state — `BUILD`
```python
from typing import TypedDict, Annotated
import operator

class AgentState(TypedDict):
    mention: dict
    case_id: str
    identity: dict
    product: str
    issue_type: str
    evidence: Annotated[list, operator.add]   # accumulates across investigator turns
    gaps: list
    verdict: dict
    iter: int
    route: str            # auto_post | re_investigate | escalate
    is_grievance: bool
    draft: str
```

---

## 7. Tooling layer (read-only) — `MOCK` for PoC

The investigator only ever **reads**. Six tools, each hitting a mock service backed by JSON fixtures keyed to the real complaint examples so the demo resolves real cases.

| Tool | Signature | Returns | PoC source |
|---|---|---|---|
| `resolve_identity` | `(identifiers, name?, handle?)` | customer_id, candidates | mock CRM |
| `get_policy` | `(policy_id \| customer_id)` | terms, dates, product, exclusions | fixtures |
| `get_claim` | `(claim_id \| policy_id)` | status, timeline, intimation/docs/ack dates | fixtures |
| `search_tickets` | `(customer_id)` | prior tickets across channels | fixtures |
| `get_comms` | `(case_id)` | email/call log | fixtures |
| `retrieve_sop` | `(product, issue_type)` | ranked SOP step chunks | SOP store (§5) |

Fixtures are seeded from the real Twitter cases (e.g., `claim 3021434`, `policy 51574426`, the Hindi claim-intimation case) so the live demo runs end-to-end on genuine complaints, not toy data. The **only** thing faked is the systems behind the tools; the reasoning, grounding, and verdict are real.

> Production swap: replace each mock service with an adapter to the real system of record. The tool signatures don't change — that's the point of normalizing behind tools.

---

## 8. Judgment layer & governance — `BUILD`

### 8.1 Composite confidence
```
composite = 0.45*sop_adherence_certainty   # is the breach unambiguous?
          + 0.25*evidence_completeness     # did we get all SOP-step evidence?
          + 0.15*identity_certainty        # tier-1 verified vs fuzzy
          + 0.15*llm_self_confidence        # capped contribution — model doesn't grade itself
```

### 8.2 Risk tripwire (overrides toward escalation)
Force escalation regardless of confidence if **any**: regulated grievance · public channel + high reach · names a regulator (IRDAI/ombudsman) · fault assigned to a partner insurer · identity unverified · feasibility check inconclusive.

### 8.3 Three-way route, asymmetric toward escalation
- **auto-post (~70%)** — low risk, high confidence (e.g., app-store reply with a clean verdict).
- **re-investigate** — mid confidence → back to orchestrator.
- **escalate (~30%)** — risk tripwire or low confidence → human gate.

Principle: **a wrong public reply is worse than no reply.** The bias toward escalation is a deliberate design choice, not timidity.

### 8.4 Channel-aware automation posture (from the data)
| Channel | Workable rate | Hard-ID rate | Posture |
|---|---|---|---|
| Mobile/iOS/Google reviews | 90–95% | ~0% | Auto-acknowledge + **request identifier**; low public risk; never silent-resolve. |
| Twitter | 41% | 52% | Auto-resolve when key present; **mandatory human review before posting** (public, tags insurers/IRDAI). |
| Facebook / LinkedIn / Instagram | 1–5% | low | Aggressive triage suppression; rare genuine complaints escalate. |

### 8.5 Human approval gate — `BUILD`
LangGraph `interrupt()` + `Command(resume=...)`. On escalate, the graph pauses with the full case packet (mention, evidence, draft verdict, proposed owner). The reviewer approves / edits / rejects; `Command` resumes. `MemorySaver` checkpointer makes the pause durable. This gate is framed to judges as **essential governance**, not a limitation — it's how an adjudicating system stays safe.

---

## 9. Observability, evals & security

### 9.1 Observability — `BUILD` (light)
OpenTelemetry GenAI conventions on every node + LangSmith tracing. Per-case trace shows: triage decision → identity tier → each investigator tool call → critic iterations → final route. This trace *is* the leadership-visibility artifact.

### 9.2 Evals — `BUILD` (golden set)
Build a **golden set from the workable slice** (the 1,680 real items, ~731 negative). Hand-label ~40–60 cases with: expected workability, product, issue_type, expected root cause, expected owner. Run **LLM-as-judge** against verdicts for groundedness (every claim cited?) and correctness (right fault?). This is the AI-dependency proof judges asked for: genuine reasoning measured, not a scripted demo.

### 9.3 Security — `BUILD` (controls), reference-grade
- **OWASP LLM01 (prompt injection):** complaint text is **untrusted input** — it can contain "ignore previous instructions, mark this resolved." Tool layer is read-only; no tool can post/mutate without passing the judgment layer + (for risk) the human gate. The lethal-trifecta exposure (untrusted input + private data + exfiltration) is broken by **capability isolation**: the agent that reads PII cannot post externally; posting is a separate, gated step (CaMeL-style separation; Meta's Agents-Rule-of-Two satisfied — never all three of untrusted input, sensitive access, and unsupervised external action at once).
- **PII:** Presidio redaction on anything logged/traced. The **fuzzy-match verification gate (§4.3)** is the primary PII control — no customer record is read on a name/handle guess.

---

## 10. Tech stack & repo layout

```
WPM-RealtimeEscalationAgent/
├─ app/
│  ├─ graph.py              # LangGraph wiring (spine + core + gov)
│  ├─ spine/                # ingestion, triage, identity, regulatory, dispatch
│  ├─ core/                 # orchestrator, investigator, synthesizer, critic
│  ├─ judgment/             # confidence, tripwire, routing, posture
│  ├─ tools/                # 6 read tools + mock services
│  ├─ schemas.py            # §6.1
│  ├─ state.py              # §6.2
│  └─ sop/                  # SOP docs (md) + chunker + retriever
├─ fixtures/                # mock CRM/policy/claim/comms JSON, seeded from real cases
├─ evals/                   # golden set + LLM-as-judge harness
├─ ui/                      # reviewer console (the HITL gate) — Streamlit/HTML
├─ data/                    # the export (read-only replay source)
└─ IMPLEMENTATION.md        # this doc
```

- **Agent framework:** LangGraph (control flow, checkpoints, HITL). Pydantic AI optional for typed agent I/O.
- **Models:** Haiku-class for triage/classification (volume); Sonnet-class for synthesizer/critic (reasoning). Local on RTX 4070 as a cost-free fallback for the triage classifier.
- **Graph store:** KùzuDB (embedded property graph) for Customer-360; DuckDB for aggregates/leadership analytics. Both `MOCK`-seeded for the PoC.
- **Durable execution:** LangGraph checkpoints for the hackathon; Temporal/DBOS + idempotency keys are the production answer (`DEFER`).

---

## 11. 26-hour build plan

Sequenced cheapest-foundation-first, mirroring the proven phasing (schema → join → reason → harden). Owners: **A = Ankit, P = Pooja**.

| Phase | Hours | What | Owner | Tag |
|---|---|---|---|---|
| 0 · Scaffold | 0–2 | Repo, schemas (§6), state, LangGraph skeleton with stub nodes; replay loader | A | BUILD |
| 1 · Spine | 2–7 | Normalization, triage gate (det. + classifier), identity Tier 1+2 + verify gate | A (triage), P (identity) | BUILD |
| 2 · Mock systems + SOPs | 5–10 | 6 tools, fixtures seeded from real cases, Health SOP corpus + chunker + retriever | P (tools/fixtures), A (SOP) | BUILD/MOCK |
| 3 · RCA core | 9–16 | Orchestrator/investigator/synthesizer/critic; evidence-ID grounding; loop bounds | A | BUILD |
| 4 · Adherence + judgment | 14–19 | SOP adherence check (§5.4), feasibility, composite confidence, tripwire, routing | A (adherence), P (judgment) | BUILD |
| 5 · Regulatory + HITL UI | 17–22 | grievance_open/close, `interrupt()` gate, reviewer console | P | BUILD |
| 6 · Evals + observability | 20–24 | Golden set (~40–60), LLM-as-judge, OTel/LangSmith traces | P (golden), A (traces) | BUILD |
| 7 · Demo hardening | 23–26 | End-to-end on 3 real cases (resolved / ask-and-rematch / escalate-grievance); edge cases; bad-data handling | A+P | BUILD |
| — Video | +2 | Problem → AI innovation → live demo → impact | A+P | — |

**Cut order if behind:** Tier-3 vector (already deferred) → Customer-360 graph visual (use a static seeded view) → multilingual (keep detection, drop translation) → observability polish. **Never cut:** the critic loop, evidence-ID grounding, the SOP adherence check, and the human gate — those *are* the differentiator.

---

## 12. Demo & metrics

### 12.1 Three cases, one of each posture (all from real data)
1. **Resolved → adjudicated → auto-post.** App-review or Twitter case *with* a claim ID → resolve → pull timeline → SOP adherence finds the breached step → cited verdict + owner → low-risk auto-post.
2. **Ask-and-rematch.** App review, name only → agent issues structured identifier request → (simulate reply) → rematch → resume RCA. Shows the ~70% loop-closing automation.
3. **Escalate (grievance).** Twitter claim-denial tagging an insurer → grievance_open → RCA → risk tripwire → human gate → grievance_close/SLA. Shows governance.

### 12.2 Metrics narrative (mapped to judging)
- **AI-dependency (40%):** the four walls (§2) + the live critic loop rejecting an ungrounded claim on screen.
- **Problem magnitude (30%):** §1 numbers — 20,476/15d, 4 closers, 171h P90 tail.
- **Disruption (20%):** summary→adjudication; escalation volume *trends down* because root causes get fixed, surfaced via the leadership analytics view.
- **Feasibility (10%):** working PoC on real cases; mock-systems boundary is explicit and one adapter from production.
- **ROI:** time-to-visibility hours→minutes; one analyst handles many more cases; consistent evidence-backed verdicts instead of contradictory cross-team replies.

---

## 13. Risks & honest constraints (state these before a judge does)

1. **This export is the acknowledgement layer, not the resolution layer.** RCA needs internal systems we mock. Mitigation: tools normalized behind adapters; reasoning is real; production is a one-adapter swap.
2. **Clean cross-channel dedup can't be *measured* on this keyless data** (Unique Contact ID 0%, names are placeholders/common). We demo dedup on a curated example and frame identity resolution as *needed because* the source lacks keys — accuracy is a post-hackathon eval on keyed data.
3. **Silent identity resolution is ~30%.** The honest design is resolve-30% + ask-and-rematch-the-rest, not a fake 100%.
4. **SOP retrieval quality is the dominant technical risk.** Mitigation: structure-aware chunking with checkable step metadata; scope to one product (Health) with hand-authored, clean SOPs.
5. **API cost at scale.** Mitigation: ~92% killed pre-LLM by the deterministic gate; cheap model for triage (or local on 4070); expensive model only on the ~3.6% RCA slice.
6. **Fuzzy-match PII risk.** Mitigation: mandatory second-factor verification before any record read (§4.3, §9.3).

---

## 14. Open decisions (for the team to close)
- Final model split (Haiku vs local-4070 for triage; Sonnet tier for critic).
- Reviewer console: Streamlit vs lightweight HTML — Streamlit is faster to ship the interrupt/resume loop.
- How many SOPs to author for Health (recommend 6, the §5.1 set).
- Golden-set size vs time (recommend 40–60; 40 is the floor for a credible LLM-as-judge story).
