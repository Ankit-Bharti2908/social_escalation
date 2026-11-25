"""Entry intake, retrieval, classification, reply, extraction & identity endpoints."""
from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException, Query, Response, status

from .. import priority, repository, services
from ..schemas import (
    CaseDetail,
    Channel,
    Classification,
    Entry,
    EntryIn,
    Extraction,
    IdentityResolution,
    ManualResolveRequest,
    PostReplyRequest,
    RcaAnalysis,
    Reply,
    ReplyDraft,
    RunTrace,
    normalize,
)

router = APIRouter(prefix="/entries", tags=["entries"])


@router.post("", response_model=Entry, status_code=status.HTTP_201_CREATED)
def create_entry(payload: EntryIn, response: Response) -> Entry:
    """Accept one inbound entry from a channel (email / linkedin / x) and store it.

    Idempotent: if the same event has already been ingested, no new row is written — the
    existing entry is returned with status ``200`` (and an ``X-Entry-Duplicate`` header).
    A freshly created entry returns ``201``.
    """
    entry = normalize(payload)
    stored, created = repository.insert_entry(entry)
    if not created:
        response.status_code = status.HTTP_200_OK
        response.headers["X-Entry-Duplicate"] = "true"
    return stored


@router.get("", response_model=list[Entry])
def list_entries(
    channel: Channel | None = Query(default=None, description="Filter by channel"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[Entry]:
    return repository.list_entries(channel=channel, limit=limit, offset=offset)


@router.get("/{entry_id}", response_model=Entry)
def get_entry(entry_id: str) -> Entry:
    entry = repository.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="entry not found")
    return entry


@router.post("/{entry_id}/classify", response_model=Classification, tags=["classification"])
def classify_entry(entry_id: str) -> Classification:
    """Run the classifier agent on the entry's content; store and return the result."""
    entry = repository.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="entry not found")
    try:
        record = services.classify_and_store(entry)
    except Exception as exc:  # surface provider/config errors instead of a bare 500
        raise HTTPException(status_code=502, detail=f"classifier failed: {exc}")
    score, band = priority.compute_priority(entry, record, None)
    repository.update_entry_projection(
        entry.id, category=record.classification.value, priority_score=score, priority_band=band
    )
    return record


@router.get(
    "/{entry_id}/classification", response_model=Classification, tags=["classification"]
)
def get_classification(entry_id: str) -> Classification:
    record = repository.latest_classification(entry_id)
    if record is None:
        raise HTTPException(status_code=404, detail="no classification for this entry")
    return record


@router.post("/{entry_id}/reply", response_model=Reply, tags=["reply"])
def reply_entry(entry_id: str) -> Reply:
    """Synthesize a personalized auto-reply for the entry; store and return it."""
    entry = repository.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="entry not found")
    classification = repository.latest_classification(entry_id)
    try:
        return services.reply_and_store(entry, classification)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"reply synthesis failed: {exc}")


@router.get("/{entry_id}/reply", response_model=Reply, tags=["reply"])
def get_reply(entry_id: str) -> Reply:
    record = repository.latest_reply(entry_id)
    if record is None:
        raise HTTPException(status_code=404, detail="no reply for this entry")
    return record


@router.post("/{entry_id}/reply/draft", response_model=Reply, tags=["reply"])
def save_reply_draft(entry_id: str, body: ReplyDraft) -> Reply:
    """Persist an operator-edited reply body without posting it."""
    reply = repository.latest_reply(entry_id)
    if reply is None:
        raise HTTPException(status_code=404, detail="no reply for this entry")
    repository.update_reply_message(reply.id, body.message)
    return repository.get_reply(reply.id)


@router.post("/{entry_id}/reply/post", response_model=Reply, tags=["reply"])
def post_reply(entry_id: str, body: PostReplyRequest) -> Reply:
    """Publish the entry's latest reply on its channel (one-click, confirm-gated in the UI).

    ``message`` overrides the stored text (an operator edit). Posts via the connector
    comment service; the channel must be linkedin/x with a post url.
    """
    entry = repository.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="entry not found")
    try:
        return services.post_existing_reply(entry, body.message)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"reply failed: {exc.response.text}")
    except Exception as exc:  # connection refused / timeout
        raise HTTPException(status_code=503, detail=f"comment service unreachable: {exc}")


@router.post("/{entry_id}/extract", response_model=Extraction, tags=["extraction"])
def extract_entry(entry_id: str) -> Extraction:
    """Run the extraction agent on the entry's content; store and return the result."""
    entry = repository.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="entry not found")
    try:
        return services.extract_and_store(entry)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"extraction failed: {exc}")


@router.get("/{entry_id}/extraction", response_model=Extraction, tags=["extraction"])
def get_extraction(entry_id: str) -> Extraction:
    record = repository.latest_extraction(entry_id)
    if record is None:
        raise HTTPException(status_code=404, detail="no extraction for this entry")
    return record


@router.post("/{entry_id}/resolve", response_model=IdentityResolution, tags=["identity"])
def resolve_entry(entry_id: str) -> IdentityResolution:
    """Resolve the entry's identity against booking data, using the latest extraction +
    the entry's author data; store and return the result."""
    entry = repository.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="entry not found")
    extraction = repository.latest_extraction(entry_id)
    try:
        return services.resolve_and_store(entry, extraction)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"identity resolution failed: {exc}")


@router.get("/{entry_id}/resolution", response_model=IdentityResolution, tags=["identity"])
def get_resolution(entry_id: str) -> IdentityResolution:
    record = repository.latest_identity(entry_id)
    if record is None:
        raise HTTPException(status_code=404, detail="no identity resolution for this entry")
    return record


@router.post("/{entry_id}/resolve/manual", response_model=CaseDetail, tags=["identity"])
def resolve_manual(entry_id: str, body: ManualResolveRequest) -> CaseDetail:
    """Human resolution of an ambiguous identity (the ``needs_human`` path).

    Pick a candidate (its ``lead_id``) or provide booking identifiers (policy no /
    registration / insured name + product). Resolves to a lead, runs RCA, composes a
    public-safe draft reply, and flips the case to ``rca_complete``. Returns the
    refreshed case detail so the UI can re-render in one fetch.
    """
    entry = repository.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="entry not found")
    if not body.has_any():
        raise HTTPException(status_code=400, detail="provide a lead_id or booking identifiers")
    try:
        services.resolve_lead_and_run_rca(
            entry,
            lead_id=body.lead_id,
            policy_no=body.policy_no,
            registration_number=body.registration_number,
            insured_name=body.insured_name,
            product=body.product,
        )
    except LookupError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"RCA failed: {exc}")
    # Recompute the projection so the case list + header reflect rca_complete.
    classification = repository.latest_classification(entry_id)
    score, band = priority.compute_priority(entry, classification, "rca_complete")
    repository.update_entry_projection(
        entry_id, outcome="rca_complete", priority_score=score, priority_band=band
    )
    detail = repository.get_case_detail(entry_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="entry not found")
    return detail


@router.post("/{entry_id}/rca", response_model=RcaAnalysis, tags=["rca"])
def rca_entry(entry_id: str) -> RcaAnalysis:
    """Run RCA for the entry, using the lead_id from its latest identity resolution."""
    entry = repository.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="entry not found")
    resolution = repository.latest_identity(entry_id)
    lead_id = resolution.candidates[0].lead_id if (resolution and resolution.candidates) else None
    if not lead_id:
        raise HTTPException(status_code=409, detail="no resolved lead_id for this entry; run /resolve first")
    try:
        return services.run_rca_and_store(lead_id, entry_id=entry_id, query=entry.content)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"RCA failed: {exc}")


@router.get("/{entry_id}/rca", response_model=RcaAnalysis, tags=["rca"])
def get_entry_rca(entry_id: str) -> RcaAnalysis:
    record = repository.latest_rca_for_entry(entry_id)
    if record is None:
        raise HTTPException(status_code=404, detail="no RCA for this entry")
    return record


@router.get("/{entry_id}/case", response_model=CaseDetail, tags=["entries"])
def get_case(entry_id: str) -> CaseDetail:
    """Everything about one entry in a single fetch (for the case-detail page)."""
    detail = repository.get_case_detail(entry_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="entry not found")
    return detail


@router.get("/{entry_id}/trace", response_model=RunTrace, tags=["entries"])
def get_trace(entry_id: str) -> RunTrace:
    """The latest pipeline run's agent-graph trace (each node + its output)."""
    run = repository.latest_run(entry_id)
    if run is None:
        raise HTTPException(status_code=404, detail="no pipeline run for this entry")
    return run
