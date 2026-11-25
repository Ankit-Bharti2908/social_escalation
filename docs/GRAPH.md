# Pipeline graph

The intake pipeline is a [LangGraph](https://langchain-ai.github.io/langgraph/) `StateGraph`
defined in [`app/graph.py`](../app/graph.py) and served at `POST /api/pipeline`.

> **Keep this doc in sync.** `app/graph.py` is the source of truth. Whenever a node or edge
> is added or changed, update the diagram + tables below, then regenerate the *canonical
> diagram* block at the bottom with:
>
> ```bash
> uv run python -c "import app.graph as g; print(g.mermaid())"
> ```

## Flow

The `rca` node is itself an **autonomous agent** (`app/rca.py`) — it is expanded inline below
to show the components that coordinate inside it; its tools all read internal PolicyBazaar
customer info (shown as one store; the individual tools are listed in the table below).

```mermaid
flowchart TD
    START(["start"]) --> entry["entry — normalize payload"]
    entry --> dedup["dedup — insert if new"]
    dedup -- duplicate --> E_DUP(["end · duplicate"])
    dedup -- new --> classify["classify — LLM agent"]
    classify -- "SPAM / NEWS" --> E_DROP(["end · dropped"])
    classify -- "APPRECIATION / FEEDBACK / LEAD" --> respond["respond — LLM reply agent"]
    classify -- "COMPLAINT / QUERY / OTHER" --> extract["extract — LLM extraction agent"]
    respond --> E_REP(["end · replied"])
    extract --> resolve["resolve — identity match vs bookings"]
    resolve -- "not id'd · conf ≤ 0.3 · complaint or has details" --> ask_details["ask_details — LLM asks for details"]
    resolve -- "not id'd · otherwise" --> human["human — needs review"]
    ask_details --> E_INFO(["end · info_requested"])
    human --> E_HUM(["end · needs_human"])

    subgraph rca["rca — autonomous RCA agent · app/rca.py"]
        direction TB
        seed["seed: read open tickets → issue / sub-issue / insurer"]
        invest{{"INVESTIGATE — LLM tool-calling loop (≤ RCA_MAX_ITERS)"}}
        custinfo[("Internal PolicyBazaar customer info<br/>calls · emails · chat · insurer comments · tickets · ticket logs · CRT Playbook SOP")]
        synth["WRITE — _synthesize (structured RcaDraft, cites fetched refs only)"]
        ground["grounding critic — _ground: drop uncited gaps · attach RcaEvidence"]
        seed --> invest
        invest <-->|"7 tools fetch evidence (+ [ref] tokens)"| custinfo
        invest -->|"enough evidence"| synth
        synth --> ground
    end

    resolve -- "identified" --> rca
    rca -- "analyzed (RcaResult)" --> rca_reply["rca_reply — draft public reply"]
    rca -- "no lead_id" --> E_RES(["end · resolved"])
    rca_reply --> E_RCA(["end · rca_complete"])
```

### Inside the `rca` node

`run_rca(lead_id, …)` is a **single tool-calling LLM agent** (there are no separate LLM
sub-agents): a deterministic **seed**, an **INVESTIGATE** tool-loop, a **WRITE** synthesis step,
and a code-level **grounding critic**. Each tool result carries bracketed `[ref]` tokens that
accumulate into an evidence catalog; synthesis (`_synthesize`) may cite only those fetched refs,
and the grounding critic (`_ground`) drops any gap whose refs weren't fetched, then attaches the
human-readable `RcaEvidence` citations. The loop is bounded by `RCA_MAX_ITERS`.

| Tool (`_TOOLS` / `_dispatch`) | Backing source | Returns |
|---|---|---|
| `get_lead_summary` | `sources.get_lead_summary` | phone-call summaries (purpose / conclusion / to-dos) |
| `get_email_summary` | `sources.get_email_summary` | email-thread summaries (problem area, takeaways, actions) |
| `get_chat_summary` | `sources.get_chat_summary` | chat-interaction summaries |
| `get_insurer_comments` | `sources.get_insurer_comments` | summarized insurer comments / updates |
| `get_open_tickets` | `sources.get_open_tickets` | open tickets (issue / sub-issue, status, insurer, ids) |
| `get_ticket_logs(ticket_id)` | `sources.get_ticket_logs` | full event log for one ticket (status, escalations, recorded RCA) |
| `retrieve_sop(issue, sub_issue, insurer)` | `sop.retrieve_sop` | matching CRT Playbook SOP / escalation-matrix rows |

`app/sources.py` serves these from offline **fixtures** (`data/rca_fixtures/`) or **live**
PolicyBazaar APIs depending on `RCA_DATA_MODE`; `app/sop.py` reads the CRT Playbook Excel.

## Nodes

| Node | Implementation | Responsibility |
|------|----------------|----------------|
| `entry` | `entry_node` | Normalize the raw channel payload into a canonical `Entry`. |
| `dedup` | `dedup_node` → `repository.insert_entry` | Persist the entry; the idempotent insert detects duplicates. |
| `classify` | `classify_node` → `services.classify_and_store` | Run the classifier agent; store the `Classification`. |
| `respond` | `respond_node` → `services.reply_and_store` | Generate and store a personalized `Reply`. |
| `extract` | `extract_node` → `services.extract_and_store` | Extract & store structured policy details (`Extraction`). |
| `resolve` | `resolve_node` → `services.resolve_and_store` | Match extracted details + author against booking data; store the `IdentityResolution`. |
| `rca` | `rca_node` → `services.run_rca_and_store` | Identified: autonomous tool-calling RCA over case sources + SOP; store the grounded `RcaAnalysis`. |
| `rca_reply` | `rca_reply_node` → `services.compose_rca_reply_and_store` | Draft a public-safe acknowledgement for the analyzed complaint (stored unposted — an operator reviews/edits/posts it from the case page). |
| `ask_details` | `ask_details_node` → `services.request_details_and_store` | Identity unclear (conf ≤ 0.3) **and** the author is a plausible locatable customer — a `COMPLAINT`, or the message surfaced a policy identifier: responder LLM asks for identifying details. |
| `human` | `human_node` | Not identified and not routed to `ask_details` — ambiguous (conf > 0.3), or a low-conf non-customer with no policy signal (e.g. a passing brand mention): leave for human review. |

## Edges

| From | Condition | To |
|------|-----------|----|
| `START` | — | `entry` |
| `entry` | — | `dedup` |
| `dedup` | duplicate / new | `END` / `classify` |
| `classify` | `SPAM`, `NEWS` | `END` |
| `classify` | `APPRECIATION`, `FEEDBACK`, `LEAD` | `respond` |
| `classify` | `COMPLAINT`, `QUERY`, `OTHER` | `extract` |
| `respond` | — | `END` |
| `extract` | — | `resolve` |
| `resolve` | identified | `rca` |
| `resolve` | not identified, `confidence <= 0.3`, and a locatable customer (`COMPLAINT` or an extracted policy identifier) | `ask_details` |
| `resolve` | not identified, otherwise (`confidence > 0.3`, or low-conf with no policy signal) | `human` |
| `rca` | analyzed (had a `lead_id`) | `rca_reply` |
| `rca` | no `lead_id` (rare) | `END` |
| `rca_reply` / `ask_details` / `human` | — | `END` |

Conditional routing lives in `_route_after_dedup`, `_route_after_classify`,
`_route_after_resolve` (which uses `_looks_like_locatable_customer` to gate `ask_details`), and
`_route_after_rca` (`_ASK_DETAILS_MAX_CONFIDENCE = 0.3`).

## Outcomes

`POST /api/pipeline` returns a `PipelineResult` whose `outcome` is one of:

| `outcome` | When | classification | reply | extraction | resolution | rca |
|-----------|------|:--:|:--:|:--:|:--:|:--:|
| `duplicate` | entry already seen — stopped at `dedup` | — | — | — | — | — |
| `dropped` | classified `SPAM` / `NEWS` | ✓ | — | — | — | — |
| `replied` | `APPRECIATION` / `FEEDBACK` / `LEAD` | ✓ | ✓ | — | — | — |
| `rca_complete` | identified (with a lead_id) — RCA produced + public reply drafted | ✓ | ✓ (draft) | ✓ | ✓ | ✓ |
| `info_requested` | not identified, `conf ≤ 0.3`, locatable customer (complaint / has policy details) | ✓ | ✓ | ✓ | ✓ | — |
| `needs_human` | not identified and not asked for details (`conf > 0.3`, or low-conf non-customer) | ✓ | — | ✓ | ✓ | — |
| `resolved` | identified but no `lead_id` to analyze (rare) | ✓ | — | ✓ | ✓ | — |

(`pending` exists in the `Outcome` enum as a fallback default but isn't produced by any node.)

## Canonical diagram (generated)

Auto-generated from the compiled graph via `app.graph.mermaid()`. Regenerate after any change
to nodes/edges (command above).

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	entry(entry)
	dedup(dedup)
	classify(classify)
	respond(respond)
	extract(extract)
	resolve(resolve)
	rca(rca)
	rca_reply(rca_reply)
	ask_details(ask_details)
	human(human)
	__end__([<p>__end__</p>]):::last
	__start__ --> entry;
	classify -. &nbsp;end&nbsp; .-> __end__;
	classify -.-> extract;
	classify -.-> respond;
	dedup -. &nbsp;end&nbsp; .-> __end__;
	dedup -.-> classify;
	entry --> dedup;
	extract --> resolve;
	rca -. &nbsp;end&nbsp; .-> __end__;
	rca -.-> rca_reply;
	resolve -.-> ask_details;
	resolve -.-> human;
	resolve -.-> rca;
	ask_details --> __end__;
	human --> __end__;
	rca_reply --> __end__;
	respond --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```
