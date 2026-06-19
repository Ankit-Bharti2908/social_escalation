"""Operational endpoints: reset the read model."""
from __future__ import annotations

from fastapi import APIRouter

from app.trace.store import get_store

router = APIRouter(prefix="/api")


@router.post("/reset")
def reset():
    get_store().reset()
    return {"ok": True}
