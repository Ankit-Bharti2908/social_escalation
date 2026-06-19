"""Leadership analytics — computed entirely from live adjudicated cases."""
from __future__ import annotations

from fastapi import APIRouter

from app.trace.store import get_store

router = APIRouter(prefix="/api")


@router.get("/analytics/summary")
def summary():
    return get_store().summary()


@router.get("/analytics/trend")
def trend():
    return {"trend": get_store().trend_by_day()}


@router.get("/analytics/channels")
def channels():
    return {"channels": get_store().channel_mix()}


@router.get("/analytics/dismissals")
def dismissals():
    return {"dismissals": get_store().dismissal_histogram()}


@router.get("/analytics/owners")
def owners():
    return {"owners": get_store().owner_breakdown()}


@router.get("/analytics/priority")
def priority():
    return {"distribution": get_store().priority_distribution()}


@router.get("/analytics/issues")
def issues():
    return {"issues": get_store().issue_breakdown()}
