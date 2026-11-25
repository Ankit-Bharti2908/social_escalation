"""Case list — the dashboard feed / worklist (entry + pipeline projection)."""
from __future__ import annotations

from fastapi import APIRouter, Query

from .. import repository
from ..schemas import CaseRow

router = APIRouter(prefix="/cases", tags=["cases"])


@router.get("", response_model=list[CaseRow])
def list_cases(
    sort: str = Query("priority", pattern="^(priority|created)$"),
    category: str | None = None,
    outcome: str | None = None,
    channel: str | None = None,
    band: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[CaseRow]:
    return repository.list_cases(
        sort=sort, category=category, outcome=outcome, channel=channel, band=band,
        limit=limit, offset=offset,
    )
