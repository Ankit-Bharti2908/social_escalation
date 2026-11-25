"""Standalone RCA endpoint — run a grounded root-cause analysis for a lead."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import repository, services
from ..schemas import RcaAnalysis

router = APIRouter(prefix="/rca", tags=["rca"])


class RcaRequest(BaseModel):
    lead_id: str | int
    issue_type: str | None = None
    sub_issue_type: str | None = None
    insurer: str | None = None
    query: str | None = None


@router.post("", response_model=RcaAnalysis)
def run_rca(req: RcaRequest) -> RcaAnalysis:
    """Autonomously gather case background for the lead and produce a grounded RCA."""
    try:
        return services.run_rca_and_store(
            str(req.lead_id),
            query=req.query,
            issue_type=req.issue_type,
            sub_issue_type=req.sub_issue_type,
            insurer=req.insurer,
        )
    except Exception as exc:  # provider/config/network errors surface clearly
        raise HTTPException(status_code=502, detail=f"RCA failed: {exc}")


@router.get("/{lead_id}", response_model=RcaAnalysis)
def get_rca(lead_id: str) -> RcaAnalysis:
    record = repository.latest_rca_for_lead(str(lead_id))
    if record is None:
        raise HTTPException(status_code=404, detail="no RCA for this lead")
    return record
