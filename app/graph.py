"""LangGraph pipeline for one inbound entry.

    START -> entry -> dedup --(duplicate)----------------------------------------> END  (duplicate)
                         └--(new)--> classify --(SPAM / NEWS)--------------------> END  (dropped)
                                              ├--(APPRECIATION/FEEDBACK/LEAD)--> respond -> END  (replied)
                                              └--(COMPLAINT/QUERY/OTHER)--> extract -> resolve --(identified)--> rca --(analyzed)--> rca_reply -> END  (rca_complete)
                                                                                              │                 └--(no lead_id)----------------> END  (resolved)
                                                                                              ├--(not id'd, conf<=0.3, complaint or has policy details)--> ask_details -> END  (info_requested)
                                                                                              └--(otherwise not identified)-------------------------------> human -> END  (needs_human)

``rca_reply`` drafts a public-safe acknowledgement for the analyzed complaint; it is stored
unposted — an operator reviews/edits and posts it (nothing is posted to a channel here).
Nodes reuse the same services as the on-demand endpoints (:mod:`app.services`), so this
module is pure orchestration — no business logic is duplicated here.
"""
from __future__ import annotations

import uuid
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import priority, repository, services, trace
from .schemas import (
    Category,
    Classification,
    Entry,
    Extraction,
    IdentityResolution,
    Outcome,
    PipelineResult,
    Product,
    RcaAnalysis,
    Reply,
    normalize,
)

_REPLY_CATEGORIES = {Category.APPRECIATION, Category.FEEDBACK, Category.LEAD}
_DROP_CATEGORIES = {Category.SPAM, Category.NEWS}
# Everything else (COMPLAINT, QUERY, OTHER) routes to extract -> resolve.

_ASK_DETAILS_MAX_CONFIDENCE = 0.3  # not identified & at/below this → ask the customer for details


class State(TypedDict, total=False):
    payload: object  # the inbound EntryIn (one of the channel models)
    entry: Entry
    is_duplicate: bool
    classification: Classification | None
    category: Category | None
    reply: Reply | None
    extraction: Extraction | None
    resolution: IdentityResolution | None
    rca: RcaAnalysis | None
    outcome: str


# ── nodes ─────────────────────────────────────────────────────────────────── #
def entry_node(state: State) -> dict:
    """Normalize the raw channel payload into a canonical Entry."""
    return {"entry": normalize(state["payload"])}


def dedup_node(state: State) -> dict:
    """Persist the entry; detect duplicates via the idempotent insert."""
    stored, created = repository.insert_entry(state["entry"])
    update: dict = {"entry": stored, "is_duplicate": not created}
    if not created:
        update["outcome"] = Outcome.DUPLICATE.value
    return update


def classify_node(state: State) -> dict:
    record = services.classify_and_store(state["entry"])
    update: dict = {"classification": record, "category": record.classification}
    if record.classification in _DROP_CATEGORIES:
        update["outcome"] = Outcome.DROPPED.value
    return update


def respond_node(state: State) -> dict:
    record = services.reply_and_store(state["entry"], state.get("classification"))
    return {"reply": record, "outcome": Outcome.REPLIED.value}


def extract_node(state: State) -> dict:
    record = services.extract_and_store(state["entry"])
    return {"extraction": record}


def resolve_node(state: State) -> dict:
    record = services.resolve_and_store(state["entry"], state.get("extraction"))
    return {"resolution": record}


def rca_node(state: State) -> dict:
    """Identified — run the RCA agent using the resolved booking's lead_id."""
    resolution = state.get("resolution")
    lead_id = resolution.candidates[0].lead_id if (resolution and resolution.candidates) else None
    if not lead_id:
        return {"outcome": Outcome.RESOLVED.value}  # identified but no lead_id to analyze
    entry = state["entry"]
    record = services.run_rca_and_store(lead_id, entry_id=entry.id, query=entry.content)
    return {"rca": record, "outcome": Outcome.RCA_COMPLETE.value}


def rca_reply_node(state: State) -> dict:
    """Compose a public-safe draft reply for the analyzed complaint (the operator reviews,
    edits and posts it — nothing is posted automatically)."""
    rca = state.get("rca")
    if rca is None:
        return {}
    try:  # best-effort — the RCA outcome stands even if reply synthesis fails
        return {"reply": services.compose_rca_reply_and_store(state["entry"], rca.result)}
    except Exception:
        return {}


def ask_details_node(state: State) -> dict:
    """Identity unclear — ask the customer for identifying details (via the responder LLM)."""
    record = services.request_details_and_store(state["entry"])
    return {"reply": record, "outcome": Outcome.INFO_REQUESTED.value}


def human_node(state: State) -> dict:
    """Identity ambiguous — leave it for a human to disambiguate from the candidates."""
    return {"outcome": Outcome.NEEDS_HUMAN.value}


# ── routing ───────────────────────────────────────────────────────────────── #
def _route_after_dedup(state: State) -> str:
    return "end" if state.get("is_duplicate") else "classify"


def _route_after_classify(state: State) -> str:
    category = state.get("category")
    if category in _REPLY_CATEGORIES:
        return "respond"
    if category in _DROP_CATEGORIES:
        return "end"
    return "extract"  # COMPLAINT / QUERY / OTHER


def _looks_like_locatable_customer(state: State) -> bool:
    """Whether it's worth asking an unidentified author for their policy details.

    Only if they're plausibly a customer with a policy to locate: an explicit
    complaint, or a message that already surfaced a policy identifier. A general
    mention / other post (no reported issue, no identifiers — e.g. someone naming
    us in a thought-leadership post) should NOT be asked for a policy number.
    """
    if state.get("category") == Category.COMPLAINT:
        return True
    ext = state.get("extraction")
    if ext is None:
        return False
    return bool(
        ext.policy_no
        or ext.insurer_name
        or ext.vehicle_registration_number
        or ext.insured_name
        or (ext.product is not None and ext.product != Product.OTHER)
    )


def _route_after_resolve(state: State) -> str:
    resolution = state.get("resolution")
    if resolution and resolution.identified:
        return "rca"
    if (
        resolution
        and resolution.confidence <= _ASK_DETAILS_MAX_CONFIDENCE
        and _looks_like_locatable_customer(state)
    ):
        return "ask_details"
    return "human"


def _route_after_rca(state: State) -> str:
    # RCA produced (had a lead_id) → draft a reply; otherwise (resolved, no lead) → end.
    return "rca_reply" if state.get("rca") else "end"


# ── assembly ──────────────────────────────────────────────────────────────── #
def build_graph():
    g = StateGraph(State)
    g.add_node("entry", entry_node)
    g.add_node("dedup", dedup_node)
    g.add_node("classify", classify_node)
    g.add_node("respond", respond_node)
    g.add_node("extract", extract_node)
    g.add_node("resolve", resolve_node)
    g.add_node("rca", rca_node)
    g.add_node("rca_reply", rca_reply_node)
    g.add_node("ask_details", ask_details_node)
    g.add_node("human", human_node)

    g.add_edge(START, "entry")
    g.add_edge("entry", "dedup")
    g.add_conditional_edges("dedup", _route_after_dedup, {"classify": "classify", "end": END})
    g.add_conditional_edges(
        "classify",
        _route_after_classify,
        {"respond": "respond", "extract": "extract", "end": END},
    )
    g.add_edge("respond", END)
    g.add_edge("extract", "resolve")
    g.add_conditional_edges(
        "resolve",
        _route_after_resolve,
        {"rca": "rca", "ask_details": "ask_details", "human": "human"},
    )
    g.add_conditional_edges("rca", _route_after_rca, {"rca_reply": "rca_reply", "end": END})
    g.add_edge("rca_reply", END)
    g.add_edge("ask_details", END)
    g.add_edge("human", END)
    return g.compile()


_graph = None


def get_graph():
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph


def run_pipeline(payload) -> PipelineResult:
    """Run one inbound payload through the graph and summarize the outcome."""
    final = get_graph().invoke({"payload": payload})
    result = PipelineResult(
        outcome=final.get("outcome", Outcome.PENDING.value),
        is_duplicate=final.get("is_duplicate", False),
        entry=final["entry"],
        classification=final.get("classification"),
        reply=final.get("reply"),
        extraction=final.get("extraction"),
        resolution=final.get("resolution"),
        rca=final.get("rca"),
    )
    # Best-effort: persist the agent trace + the entry projection. Never fail the pipeline.
    try:
        trace.record_run(uuid.uuid4().hex, result.entry.id, result)
        score, band = priority.compute_priority(
            result.entry, result.classification, result.outcome.value
        )
        repository.update_entry_projection(
            result.entry.id,
            category=result.classification.classification.value if result.classification else None,
            outcome=result.outcome.value,
            priority_score=score,
            priority_band=band,
        )
    except Exception:
        pass
    return result


def mermaid() -> str:
    """Render the compiled pipeline as a Mermaid diagram (the structural source of truth).

    Regenerate the diagram in ``docs/GRAPH.md`` with::

        uv run python -c "import app.graph as g; print(g.mermaid())"
    """
    return get_graph().get_graph().draw_mermaid()
