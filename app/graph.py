"""LangGraph wiring: deterministic spine -> agentic RCA core -> judgment/governance.

PHASE 0: every node is a STUB that emits a trace event, sets the minimal state the
routers need to traverse the full topology, and returns a partial update. The topology
(nodes + conditional edges) is the real, final shape — later phases swap stub bodies for
real implementations without touching the wiring. This is what enforces the §2 invariants
structurally rather than by prose.
"""
from __future__ import annotations

from functools import lru_cache

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.config import settings
from app.core.critic import critique
from app.core.draft import compose_draft
from app.core.draft import compose_identifier_request
from app.core.investigator import investigate
from app.core.orchestrator import orchestrate, plan_summary
from app.core.synthesizer import synthesize
from app.judgment.feasibility import check_feasibility
from app.judgment.routing import decide_route
from app.judgment.tripwire import risk_tripwire
from app.schemas import CanonicalMention, ExtractedIdentifier
from app.spine.identity import infer_kind, manual_resolution
from app.spine.identity import rematch as identity_rematch
from app.spine.identity import resolve as identity_resolve
from app.spine.regulatory import (
    apply_decision,
    build_hitl_packet,
    detect_grievance,
    open_grievance,
)
from app.spine.triage import run_triage
from app.state import AgentState
from app.trace.store import emit, get_store


def _touch(state: AgentState, **fields) -> None:
    cid = state.get("case_id")
    if cid:
        get_store().upsert_case(cid, **fields)


# ── Deterministic spine ──────────────────────────────────────────────────────
async def triage_node(state: AgentState) -> dict:
    cid = state["case_id"]
    mention = CanonicalMention.model_validate(state["mention"])
    result = await run_triage(mention)
    t = result.model_dump(mode="json")
    display = dict(mention_id=mention.mention_id, source=mention.source,
                   sub_source=mention.sub_source,
                   author=mention.author_handle or mention.author_name,
                   text=mention.text)
    if result.workable:
        emit(cid, "triage", "triage", "decision",
             f"workable · {t['product']}/{t['issue_type']}/{t['sub_issue_type']} · sev {t['severity']}",
             **{k: t[k] for k in ("workable", "product", "issue_type",
                                  "sub_issue_type", "sentiment", "severity")})
        _touch(state, status="triaged", workable=1, product=t["product"],
               issue_type=t["issue_type"], sub_issue_type=t["sub_issue_type"],
               severity=t["severity"], sentiment=t["sentiment"], **display)
    else:
        emit(cid, "triage", "triage", "decision",
             f"dismissed · {t.get('dismissal_reason')}",
             workable=False, dismissal_reason=t.get("dismissal_reason"))
        _touch(state, status="dismissed", workable=0, sentiment=t["sentiment"],
               severity=t["severity"], dismissal_reason=t.get("dismissal_reason"), **display)
    return {"triage": t, "product": t["product"],
            "issue_type": t["issue_type"], "sub_issue_type": t["sub_issue_type"]}


def route_after_triage(state: AgentState) -> str:
    return "identity" if state.get("triage", {}).get("workable") else "dismiss"


def dismiss_node(state: AgentState) -> dict:
    emit(state["case_id"], "dismiss", "triage", "decision", "[stub] dismissed (non-workable)")
    _touch(state, status="dismissed")
    return {}


def identity_node(state: AgentState) -> dict:
    cid = state["case_id"]
    mention = CanonicalMention.model_validate(state["mention"])
    res = identity_resolve(mention)
    status = "verified" if res.verified else ("ask" if res.needs_request else "unresolved")
    emit(cid, "identity", "identity", "decision",
         f"tier {res.tier} · {status}" + (f" · {res.customer_id}" if res.customer_id else ""),
         tier=res.tier, customer_id=res.customer_id, verified=res.verified,
         candidates=res.candidates, needs_request=res.needs_request,
         second_factor_kind=res.second_factor_kind)
    _touch(state, identity_tier=res.tier)
    return {"identity": res.model_dump(mode="json")}


def route_after_identity(state: AgentState) -> str:
    return "ask_identifier" if state.get("identity", {}).get("needs_request") else "regulatory"


async def ask_identifier_node(state: AgentState) -> dict:
    cid = state["case_id"]
    ident = state.get("identity", {})
    kind = ident.get("second_factor_kind") or "registered_phone"
    candidates = ident.get("candidates", [])
    channel = state.get("mention", {}).get("source", "")
    # Suggested customer-facing outreach the reviewer can edit + approve to post on-channel.
    outreach = await compose_identifier_request(state, kind, candidates)
    emit(cid, "ask_identifier", "identity", "interrupt",
         f"requesting {kind}", second_factor_kind=kind, candidates=candidates,
         channel=channel, outreach_draft=outreach)
    _touch(state, status="awaiting_identifier")
    # Durable pause: resumes via Command(resume={...}) — same mechanism as the HITL gate.
    reply = interrupt({"kind": "identifier_request", "requested": kind,
                       "case_id": cid, "candidates": candidates,
                       "channel": channel, "outreach_draft": outreach})
    emit(cid, "ask_identifier", "identity", "resume", "reply received")
    return {"awaiting_identifier": False, "requested_identifier_kind": kind,
            "identifier_reply": reply or {}}


async def rematch_node(state: AgentState) -> dict:
    cid = state["case_id"]
    mention = CanonicalMention.model_validate(state["mention"])
    prior = state.get("identity", {})
    reply = state.get("identifier_reply") or {}
    res = identity_rematch(mention, reply, candidates=prior.get("candidates", []))

    update: dict = {}
    # Manual resolver: the reviewer asserts an identifier. Trust it if the CRM has no match,
    # and inject a claim/policy id into the mention so the investigator fetches that record.
    if reply.get("manual"):
        value = str(reply.get("identifier") or "").strip()
        res = manual_resolution(value, res if res.customer_id and res.verified else None)
        kind = (reply.get("kind") or "").strip() or infer_kind(value)
        if value and kind in ("claim", "policy"):
            idents = list(mention.extracted_identifiers)
            if not any(i.kind == kind and i.value == value for i in idents):
                idents.append(ExtractedIdentifier(kind=kind, value=value, confidence=1.0))
                mention = mention.model_copy(update={"extracted_identifiers": idents})
                update["mention"] = mention.model_dump(mode="json")

    emit(cid, "rematch", "identity", "resume",
         f"tier {res.tier} · {'verified' if res.verified else 'unresolved'}"
         + (f" · {res.customer_id}" if res.customer_id else "")
         + (" · manual" if reply.get("manual") else ""),
         tier=res.tier, customer_id=res.customer_id, verified=res.verified,
         manual=bool(reply.get("manual")))
    _touch(state, identity_tier=res.tier)
    update["identity"] = res.model_dump(mode="json")
    return update


def route_after_rematch(state: AgentState) -> str:
    ident = state.get("identity", {})
    return "regulatory" if ident.get("customer_id") and ident.get("verified") else "dismiss"


def regulatory_node(state: AgentState) -> dict:
    cid = state["case_id"]
    is_grievance = detect_grievance(state)
    emit(cid, "regulatory", "regulatory", "decision", f"grievance={is_grievance}",
         is_grievance=is_grievance)
    return {"is_grievance": is_grievance}


def route_after_regulatory(state: AgentState) -> str:
    return "grievance_open" if state.get("is_grievance") else "orchestrator"


def grievance_open_node(state: AgentState) -> dict:
    cid = state["case_id"]
    g = open_grievance(cid)
    emit(cid, "grievance_open", "regulatory", "decision",
         f"grievance opened · SLA {g['sla_hours'] // 24}d", grievance_id=g["grievance_id"])
    _touch(state, status="grievance_open", is_grievance=1, grievance_id=g["grievance_id"])
    return {"grievance_id": g["grievance_id"], "is_grievance": True}


# ── Agentic RCA core ─────────────────────────────────────────────────────────
def orchestrator_node(state: AgentState) -> dict:
    cid = state["case_id"]
    emit(cid, "orchestrator", "rca", "decision", plan_summary(state))
    _touch(state, status="investigating")
    return orchestrate(state)


async def investigator_node(state: AgentState) -> dict:
    cid = state["case_id"]
    out = await investigate(state)
    new_ev = out.get("evidence", [])
    sop = out.get("sop", {})
    breached = out.get("adherence", {}).get("breached_step")
    summary = (f"gathered {len(new_ev)} evidence" + (f" · SOP {sop.get('sop_id')}" if sop else "")
               + (f" · breach {breached['step_id']}/{breached['actor']}" if breached else ""))
    emit(cid, "investigator", "rca", "tool_result", summary,
         evidence_ids=[e["evidence_id"] for e in new_ev])
    return out


async def synthesizer_node(state: AgentState) -> dict:
    cid = state["case_id"]
    out = await synthesize(state)
    v = out.get("verdict", {})
    cited = [c for claim in v.get("causal_chain", []) for c in claim.get("cites", [])]
    emit(cid, "synthesizer", "rca", "decision",
         f"verdict · fault={v.get('fault') or '—'} · {len(v.get('causal_chain', []))} claim(s)",
         evidence_ids=cited)
    return out


def critic_node(state: AgentState) -> dict:
    cid = state["case_id"]
    it = state.get("iter", 0) + 1
    out = critique(state)
    r = out["review"]
    emit(cid, "critic", "rca", "iteration",
         f"grounded={r['grounded']} · conf {r['confidence']:.2f}"
         + (f" · rejected {len(r['rejected_claims'])}" if r["rejected_claims"] else ""),
         iter=it, grounded=r["grounded"], confidence=r["confidence"], gaps=r["gaps"])
    return {**out, "iter": it}


def route_after_critic(state: AgentState) -> str:
    review = state.get("review", {})
    if review.get("grounded") and review.get("confidence", 0) >= settings.confidence_threshold:
        return "judgment"
    if state.get("iter", 0) >= settings.max_investigation_iters:
        return "judgment"  # INCONCLUSIVE -> judgment will escalate
    return "orchestrator"


# ── Judgment + governance ────────────────────────────────────────────────────
def judgment_node(state: AgentState) -> dict:
    cid = state["case_id"]
    feasibility = check_feasibility(state)
    verdict = dict(state.get("verdict", {}))

    # Feasibility can reassign fault on denial cases (wrongful denial -> insurer; excluded -> external).
    hint = feasibility.get("fault_hint")
    if hint and state.get("issue_type") in ("cashless", "claim_denial") \
            and verdict.get("fault") in ("", "PB-ops", "insurer"):
        verdict["fault"] = hint
        if hint == "insurer":
            owner = (state.get("adherence") or {}).get("owner", "Grievance Redressal")
            verdict["proposed_owner"] = f"{owner} (contest wrongful denial with insurer)"
        elif hint == "external":
            verdict["proposed_owner"] = "Customer guidance (claim outside policy terms)"

    trip = risk_tripwire(state, feasibility=feasibility, verdict=verdict)
    routed = decide_route(state, feasibility=feasibility, verdict=verdict, tripwire=trip)
    r, conf = routed["route"], routed["confidence"]
    verdict["confidence"] = conf
    if r == "escalate" and not state.get("review", {}).get("grounded"):
        verdict["status"] = "INCONCLUSIVE"

    emit(cid, "judgment", "judgment", "decision",
         f"route={r} · conf {conf:.2f}"
         + (f" · tripwire: {','.join(trip['reasons'])}" if trip["reasons"] else ""),
         route=r, confidence=conf, tripwire=trip["reasons"], in_policy=feasibility.get("in_policy"))
    _touch(state, route=r, confidence=conf, fault=verdict.get("fault"),
           proposed_owner=verdict.get("proposed_owner"))
    return {"feasibility": feasibility, "tripwire": trip, "route": r,
            "posture": routed["posture"], "verdict": verdict}


def route_after_judgment(state: AgentState) -> str:
    return {"auto_post": "draft", "re_investigate": "orchestrator",
            "escalate": "hitl"}.get(state.get("route", "escalate"), "hitl")


async def draft_node(state: AgentState) -> dict:
    cid = state["case_id"]
    draft = await compose_draft(state)
    verdict = dict(state.get("verdict", {}))
    verdict["draft_reply"] = draft
    emit(cid, "draft", "governance", "decision", "drafted public reply")
    return {"draft": draft, "verdict": verdict}


async def hitl_node(state: AgentState) -> dict:
    cid = state["case_id"]
    verdict = dict(state.get("verdict", {}))
    verdict["draft_reply"] = await compose_draft(state)
    packet = build_hitl_packet({**state, "verdict": verdict}, draft=verdict["draft_reply"])

    emit(cid, "hitl", "governance", "interrupt", "paused for human approval",
         tripwire=state.get("tripwire", {}).get("reasons", []))
    _touch(state, status="awaiting_review")
    # Durable pause on the checkpointer; resumes via Command(resume={"action": ...}).
    decision = interrupt(packet)

    v, action = apply_decision(verdict, decision)
    emit(cid, "hitl", "governance", "resume", f"reviewer: {action}", action=action)
    return {"verdict": v, "review_decision": action, "draft": v.get("draft_reply", "")}


def route_after_hitl(state: AgentState) -> str:
    return "close" if state.get("review_decision") == "reject" else "post"


def post_node(state: AgentState) -> dict:
    cid = state["case_id"]
    v = dict(state.get("verdict", {}))
    auto = state.get("route") == "auto_post"
    v["status"] = "POSTED" if auto else "APPROVED"
    emit(cid, "post", "governance", "decision",
         "posted to channel" if auto else "approved & routed to owner")
    _touch(state, status="auto_posted" if auto else "human_approved")
    return {"verdict": v}


def close_node(state: AgentState) -> dict:
    cid = state["case_id"]
    v = dict(state.get("verdict", {}))
    v["status"] = "REJECTED"
    emit(cid, "close", "governance", "decision", "closed without posting (reviewer rejected)")
    _touch(state, status="rejected")
    return {"verdict": v}


def route_grievance_close(state: AgentState) -> str:
    return "grievance_close" if state.get("is_grievance") else "END"


def grievance_close_node(state: AgentState) -> dict:
    cid = state["case_id"]
    gid = state.get("grievance_id")
    emit(cid, "grievance_close", "regulatory", "decision", f"grievance {gid} SLA reconciled")
    _touch(state, status="grievance_closed")
    return {}


# ── Wiring ───────────────────────────────────────────────────────────────────
def build_graph():
    g = StateGraph(AgentState)

    for name, fn in {
        "triage": triage_node, "dismiss": dismiss_node, "identity": identity_node,
        "ask_identifier": ask_identifier_node, "rematch": rematch_node,
        "regulatory": regulatory_node, "grievance_open": grievance_open_node,
        "orchestrator": orchestrator_node, "investigator": investigator_node,
        "synthesizer": synthesizer_node, "critic": critic_node,
        "judgment": judgment_node, "draft": draft_node, "hitl": hitl_node,
        "post": post_node, "close": close_node, "grievance_close": grievance_close_node,
    }.items():
        g.add_node(name, fn)

    g.add_edge(START, "triage")
    g.add_conditional_edges("triage", route_after_triage,
                            {"identity": "identity", "dismiss": "dismiss"})
    g.add_edge("dismiss", END)
    g.add_conditional_edges("identity", route_after_identity,
                            {"ask_identifier": "ask_identifier", "regulatory": "regulatory"})
    g.add_edge("ask_identifier", "rematch")
    g.add_conditional_edges("rematch", route_after_rematch,
                            {"regulatory": "regulatory", "dismiss": "dismiss"})
    g.add_conditional_edges("regulatory", route_after_regulatory,
                            {"grievance_open": "grievance_open", "orchestrator": "orchestrator"})
    g.add_edge("grievance_open", "orchestrator")

    g.add_edge("orchestrator", "investigator")
    g.add_edge("investigator", "synthesizer")
    g.add_edge("synthesizer", "critic")
    g.add_conditional_edges("critic", route_after_critic,
                            {"judgment": "judgment", "orchestrator": "orchestrator"})

    g.add_conditional_edges("judgment", route_after_judgment,
                            {"draft": "draft", "orchestrator": "orchestrator", "hitl": "hitl"})
    g.add_edge("draft", "post")
    g.add_conditional_edges("hitl", route_after_hitl, {"post": "post", "close": "close"})
    g.add_conditional_edges("post", route_grievance_close,
                            {"grievance_close": "grievance_close", "END": END})
    g.add_conditional_edges("close", route_grievance_close,
                            {"grievance_close": "grievance_close", "END": END})
    g.add_edge("grievance_close", END)

    return g.compile(checkpointer=MemorySaver())


@lru_cache(maxsize=1)
def get_graph():
    return build_graph()
