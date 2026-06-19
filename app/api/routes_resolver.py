"""Surface i-b — identity resolution console.

Two actions on a case paused at `ask_identifier` (status `awaiting_identifier`):
  • POST /case/{id}/outreach  — approve & "post" the suggested message asking the customer
    to share an identifier. Records the send (channel seam is a no-op stub); does NOT resume.
  • POST /case/{id}/resolve   — a reviewer supplies an identifier; resume the graph with a
    human-asserted identity so RCA runs. Keyed by thread_id=case_id like the HITL gate.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core.channels import post_to_channel
from app.service import get_case_state, resume_case
from app.trace.store import emit

router = APIRouter(prefix="/api")


class Outreach(BaseModel):
    message: str


class Resolve(BaseModel):
    identifier: str
    kind: str | None = None  # auto | lead | policy | claim | phone | email


def _require_identifier_pause(case_id: str) -> dict:
    """Return the interrupt packet, or raise if the case isn't paused for an identifier."""
    state = get_case_state(case_id)
    if not state["values"]:
        raise HTTPException(status_code=404, detail="case not found")
    packet = state.get("interrupt") or {}
    if not state["paused"] or packet.get("kind") != "identifier_request":
        raise HTTPException(status_code=409, detail="case is not awaiting an identifier")
    return packet


@router.post("/case/{case_id}/outreach")
async def post_outreach(case_id: str, body: Outreach):
    packet = _require_identifier_pause(case_id)
    message = (body.message or "").strip()
    if not message:
        raise HTTPException(status_code=422, detail="message is required")
    channel = packet.get("channel") or ""
    result = await post_to_channel(channel, message, case_id=case_id)
    emit(case_id, "outreach", "identity", "decision",
         f"outreach posted to {channel or 'channel'}"
         + (" (simulated)" if result.get("simulated") else ""),
         channel=channel, message=message, simulated=result.get("simulated", True))
    # Case stays paused awaiting the customer's reply — no resume here.
    return {"case_id": case_id, "channel": channel, "result": result}


@router.post("/case/{case_id}/resolve")
async def post_resolve(case_id: str, body: Resolve):
    _require_identifier_pause(case_id)
    identifier = (body.identifier or "").strip()
    if not identifier:
        raise HTTPException(status_code=422, detail="identifier is required")
    kind = (body.kind or "").strip()
    kind = "" if kind in ("", "auto", "lead") else kind  # 'lead'/'auto' -> let resolver infer
    final = await resume_case(
        case_id, {"identifier": identifier, "kind": kind, "manual": True})
    verdict = final.get("verdict", {})
    return {"case_id": case_id, "status": verdict.get("status"),
            "route": final.get("route"), "identity": final.get("identity", {}),
            "verdict": verdict}
