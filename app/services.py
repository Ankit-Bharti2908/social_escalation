"""Application services shared by the on-demand endpoints and the pipeline graph.

These wrap an agent call + persistence so the logic lives in exactly one place.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from . import bookings, classifier, connector, extractor, rca, repository, resolver, responder
from .schemas import (
    Channel,
    Classification,
    Entry,
    Extraction,
    IdentityCandidate,
    IdentityResolution,
    RcaAnalysis,
    RcaResult,
    Reply,
    ReplyContext,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def classify_and_store(entry: Entry) -> Classification:
    """Classify an entry's content and persist the result."""
    result, model = classifier.classify(entry.content)
    record = Classification(
        id=uuid.uuid4().hex,
        entry_id=entry.id,
        classification=result.classification,
        confidence=result.confidence,
        reason=result.reason,
        model=model,
        created_at=_now(),
    )
    return repository.insert_classification(record)


def reply_and_store(entry: Entry, classification: Classification | None) -> Reply:
    """Synthesize a personalized reply for an entry and persist it."""
    context = ReplyContext(
        channel=entry.channel,
        author_handle=entry.author_handle,
        author_name=entry.author_name,
        subject=entry.subject,
        content=entry.content,
        category=classification.classification if classification else None,
        classification_reason=classification.reason if classification else None,
    )
    message, model = responder.synthesize_reply(context)
    record = Reply(
        id=uuid.uuid4().hex,
        entry_id=entry.id,
        message=message,
        category=classification.classification if classification else None,
        model=model,
        created_at=_now(),
    )
    return repository.insert_reply(record)


def extract_and_store(entry: Entry) -> Extraction:
    """Extract structured insurance details from an entry and persist them."""
    result, model = extractor.extract(entry.content)
    record = Extraction(
        id=uuid.uuid4().hex,
        entry_id=entry.id,
        insured_name=result.insured_name,
        insurer_name=result.insurer_name,
        product=result.product,
        policy_no=result.policy_no,
        plan_name=result.plan_name,
        vehicle_registration_number=result.vehicle_registration_number,
        model=model,
        created_at=_now(),
    )
    return repository.insert_extraction(record)


def resolve_and_store(
    entry: Entry, extraction: Extraction | None
) -> IdentityResolution:
    """Resolve the entry's identity against booking data and persist the result."""
    result = resolver.resolve(extraction, entry)
    record = IdentityResolution(
        id=uuid.uuid4().hex,
        entry_id=entry.id,
        identified=result.identified,
        confidence=result.confidence,
        candidate_count=len(result.candidates),
        candidates=result.candidates,
        created_at=_now(),
    )
    return repository.insert_identity(record)


def run_rca_and_store(
    lead_id,
    *,
    entry_id: str | None = None,
    query: str | None = None,
    issue_type: str | None = None,
    sub_issue_type: str | None = None,
    insurer: str | None = None,
) -> RcaAnalysis:
    """Run the RCA agent for a lead and persist the result."""
    result, model = rca.run_rca(
        lead_id, query=query, issue_type=issue_type, sub_issue_type=sub_issue_type, insurer=insurer
    )
    record = RcaAnalysis(
        id=uuid.uuid4().hex,
        entry_id=entry_id,
        lead_id=str(lead_id),
        result=result,
        model=model,
        created_at=_now(),
    )
    return repository.insert_rca(record)


def request_details_and_store(entry: Entry) -> Reply:
    """Generate (and store) a reply asking the customer for identifying details."""
    message, model = responder.synthesize_detail_request(entry)
    record = Reply(
        id=uuid.uuid4().hex,
        entry_id=entry.id,
        message=message,
        category=None,
        model=model,
        created_at=_now(),
    )
    return repository.insert_reply(record)


def compose_rca_reply_and_store(entry: Entry, rca_result: RcaResult) -> Reply:
    """Compose a public-safe acknowledgement for an analyzed complaint and store it.

    The reply is a draft — it is NOT posted; an operator reviews/edits and posts it
    from the case page (see :func:`post_existing_reply`).
    """
    message, model = responder.synthesize_rca_reply(entry, rca_result)
    record = Reply(
        id=uuid.uuid4().hex,
        entry_id=entry.id,
        message=message,
        category=None,
        model=model,
        created_at=_now(),
    )
    return repository.insert_reply(record)


def post_existing_reply(entry: Entry, message: str | None = None) -> Reply:
    """Publish the entry's latest reply on its channel (one-click, human-triggered).

    ``message`` overrides the stored text (an operator edit). Raises ``LookupError`` if
    there is no reply and ``ValueError`` if the channel isn't postable; connector/HTTP
    errors propagate to the caller (the router maps them to 502/503).
    """
    reply = repository.latest_reply(entry.id)
    if reply is None:
        raise LookupError("no reply to post for this entry")
    if entry.channel not in (Channel.LINKEDIN, Channel.X) or not entry.url:
        raise ValueError("entry channel is not postable (needs a linkedin/x post url)")
    text = (message if message is not None else reply.message).strip()
    if not text:
        raise ValueError("reply message is empty")
    if message is not None and text != reply.message:
        repository.update_reply_message(reply.id, text)
    data = connector.comment(entry.url, text, entry.channel.value)
    status = str(data.get("status") or "posted")
    repository.mark_reply_posted(reply.id, status, _now())
    return repository.get_reply(reply.id)


def resolve_lead_and_run_rca(
    entry: Entry,
    *,
    lead_id: str | None = None,
    policy_no: str | None = None,
    registration_number: str | None = None,
    insured_name: str | None = None,
    product: str | None = None,
) -> RcaAnalysis:
    """Human-resolved identity → run RCA.

    Resolve a ``lead_id`` directly, or look one up from booking identifiers (policy no /
    registration / insured name) against the bookings DB. Store the (now identified)
    resolution, run RCA, compose a draft reply, and flip the case outcome to
    ``rca_complete``. Raises ``LookupError`` if no lead_id can be resolved.
    """
    booking: dict | None = None
    if not lead_id:
        rows: list[dict] = []
        if policy_no:
            rows = bookings.by_policy(bookings.norm_id(policy_no))
        if not rows and registration_number:
            rows = bookings.by_regno(bookings.norm_id(registration_number))
        if not rows and insured_name:
            rows = bookings.by_name(bookings.norm_name(insured_name), product=product)
        if rows:
            booking = rows[0]
            lead_id = booking.get("lead_id")
    if not lead_id:
        raise LookupError("could not resolve a lead_id from the provided details")

    b = booking or {}
    candidate = IdentityCandidate(
        customer_id=b.get("customer_id"),
        lead_id=str(lead_id),
        insured_name=b.get("insured_name") or insured_name,
        product=b.get("product") or product,
        insurer=b.get("insurer"),
        plan_name=b.get("plan_name"),
        policy_no=b.get("policy_no") or policy_no,
        registration_number=b.get("registration_number") or registration_number,
        score=1.0,
        matched_on=["manual"],
    )
    repository.insert_identity(
        IdentityResolution(
            id=uuid.uuid4().hex,
            entry_id=entry.id,
            identified=True,
            confidence=1.0,
            candidate_count=1,
            candidates=[candidate],
            created_at=_now(),
        )
    )
    record = run_rca_and_store(lead_id, entry_id=entry.id, query=entry.content)
    try:
        compose_rca_reply_and_store(entry, record.result)
    except Exception:
        pass  # best-effort draft reply; RCA already persisted
    repository.set_run_outcome(entry.id, "rca_complete")
    return record
