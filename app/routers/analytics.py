"""Dashboard analytics aggregates."""
from __future__ import annotations

from fastapi import APIRouter, Query

from .. import repository
from ..schemas import AnalyticsSummary, TimeseriesPoint

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary", response_model=AnalyticsSummary)
def summary() -> AnalyticsSummary:
    return repository.analytics_summary()


@router.get("/timeseries", response_model=list[TimeseriesPoint])
def timeseries(days: int = Query(30, ge=1, le=365)) -> list[TimeseriesPoint]:
    return repository.analytics_timeseries(days)
