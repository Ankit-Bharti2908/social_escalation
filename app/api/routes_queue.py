"""Live case queue / worklist — priority-sorted by default."""
from __future__ import annotations

from fastapi import APIRouter

from app.trace.store import get_store

router = APIRouter(prefix="/api")


@router.get("/queue")
def queue(status: str | None = None, source: str | None = None,
          product: str | None = None, workable_only: bool = False,
          trending_only: bool = False, sort: str = "priority"):
    cases = get_store().list_cases(status=status, source=source, product=product)
    if workable_only:
        cases = [c for c in cases if c.get("workable")]
    if trending_only:
        cases = [c for c in cases if c.get("trending")]
    if sort == "priority":
        cases.sort(key=lambda c: (c.get("priority") or 0), reverse=True)
    elif sort == "virality":
        cases.sort(key=lambda c: (c.get("virality") or 0), reverse=True)
    return {"count": len(cases), "cases": cases}
