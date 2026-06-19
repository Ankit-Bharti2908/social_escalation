"""Investigator — executes read-only MCP tool calls and wraps every returned fact as a citable
Evidence object (IMPLEMENTATION.md §4.2). Evidence accumulates in state via operator.add.

It also computes the deterministic adherence report here (it is a pure function of the gathered
claim/policy facts vs the SOP), so the synthesizer and judgment layers share one grounded view.
"""
from __future__ import annotations

from app.judgment.adherence import check_adherence
from app.mcp_client.tools import ToolGateway, make_evidence, shared_gateway

_CLAIM_FIELDS = ["status", "claim_type", "intimation_date", "docs_received_date",
                 "intimation_forwarded_date", "insurer_ack_date", "settlement_date",
                 "claimed_amount", "settled_amount", "insurer", "denial_reason"]
_POLICY_FIELDS = ["status", "product", "sum_insured", "start_date", "application_date",
                  "issued_date", "cancellation_date", "refund_amount", "refund_status",
                  "refund_initiated_date", "free_look", "ped_disclosed", "ped_waiting_over",
                  "exclusions"]


def _ident(mention: dict, kind: str) -> str:
    for i in mention.get("extracted_identifiers", []):
        if i.get("kind") == kind:
            return i.get("value") or ""
    return ""


def _dump(evs) -> list[dict]:
    return [e.model_dump(mode="json") for e in evs]


async def investigate(state: dict, gateway: ToolGateway | None = None) -> dict:
    if state.get("sop"):  # already gathered on a prior iteration
        return {}

    mention = state.get("mention", {})
    identity = state.get("identity", {})
    cust = identity.get("customer_id") or ""
    product = state.get("product") or "health"
    issue = state.get("issue_type") or "other"
    sub = state.get("sub_issue_type") or ""
    claim_id = _ident(mention, "claim")
    policy_id = _ident(mention, "policy")

    injected = gateway or shared_gateway()
    own_gw = injected is None
    gw = injected or ToolGateway()
    if own_gw:
        await gw.start()
    try:
        # Fetch systems-of-record first so we can trust the policy's product over the
        # text-only triage guess (which is often "unknown" — the post never says "health").
        claim = await gw.call("get_claim", claim_id=claim_id, policy_id=policy_id, customer_id=cust) or {}
        policy = await gw.call("get_policy", policy_id=policy_id, customer_id=cust) or {}
        eff_product = (policy.get("product") if policy else None) or product or "health"
        sop = await gw.call("retrieve_sop", product=eff_product, issue_type=issue, sub_issue_type=sub) or {}
        tickets = (await gw.call("search_tickets", customer_id=cust)) if cust else []
        comms = (await gw.call("get_comms", customer_id=cust)) if cust else []
    finally:
        if own_gw:
            await gw.close()

    evidence: list[dict] = []
    if sop:
        sop_data = {s["step_id"]: f"{s['action']} (actor={s['actor']}, sla={s.get('sla_hours')}h)"
                    for s in sop.get("steps", [])}
        evidence += _dump(make_evidence("sop_store", sop["sop_id"], sop_data))
    if claim:
        ckey = claim.get("claim_id") or "claim"
        evidence += _dump(make_evidence("claim_service", ckey, claim, fields=_CLAIM_FIELDS))
    if policy:
        pkey = policy.get("policy_id") or policy.get("application_id") or "policy"
        evidence += _dump(make_evidence("policy_service", pkey, policy, fields=_POLICY_FIELDS))
    if tickets:
        chans = ",".join(sorted({t.get("channel", "") for t in tickets}))
        evidence += _dump(make_evidence("ticket_service", cust or "cust",
                                        {"prior_tickets": len(tickets), "channels": chans}))
    if comms:
        evidence += _dump(make_evidence("comms_service", cust or "cust",
                                        {"comms_count": len(comms),
                                         "last_summary": comms[-1].get("summary", "")}))

    facts = {**(policy or {}), **(claim or {})}
    adherence = check_adherence(sop, facts) if sop else {}
    return {"evidence": evidence, "sop": sop, "facts": facts, "adherence": adherence}
