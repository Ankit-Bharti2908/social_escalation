"""Domain schemas for inbound entries.

An *entry* is a single inbound complaint/mention from one channel. Each channel has its
own validated payload (discriminated on the channel tag — accepted as either ``platform``
or ``channel``), so callers send exactly the fields that channel provides. Every payload is
then normalized via :func:`normalize` into a single canonical :class:`Entry` that we store.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field


class Channel(str, Enum):
    EMAIL = "email"
    LINKEDIN = "linkedin"
    X = "x"


def _now() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- #
# Inbound payloads — one model per channel, discriminated on the channel tag.  #
# The tag field is named `channel` but is accepted as `platform` too (the      #
# collector's key); `populate_by_name` keeps `channel` working as well.        #
# --------------------------------------------------------------------------- #
class _BaseIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    # When the channel actually received the message. Defaults to "now" if omitted.
    received_at: datetime | None = None


class EmailEntryIn(_BaseIn):
    channel: Literal["email"] = Field("email", validation_alias="platform")
    from_address: str = Field(..., description="Sender's email address")
    to_addresses: list[str] = Field(
        default_factory=list, description="Recipient email addresses (may be several)"
    )
    cc: list[str] = Field(default_factory=list)
    subject: str | None = None
    body: str = Field(..., min_length=1, description="Email body")
    message_id: str | None = Field(default=None, description="RFC822 Message-ID")


class LinkedInEntryIn(BaseModel):
    """Mirrors the LinkedIn collector payload."""

    model_config = ConfigDict(populate_by_name=True)

    channel: Literal["linkedin"] = Field("linkedin", validation_alias="platform")
    id: str | None = None  # collector's id for the post → Entry.external_id
    author_name: str = Field(..., min_length=1)
    author_handle: str | None = None
    author_url: str | None = None
    followers: int | None = None
    post_url: str | None = None
    posted_at: str | None = None  # relative string from the collector, e.g. "1h"
    text: str = Field(..., min_length=1)
    pb_mention_type: str | None = None
    pb_tagged: int = 0
    pb_mentioned: int = 0
    category: str | None = None  # the collector's own category, e.g. "review"
    sentiment: str | None = None  # the collector's own sentiment, e.g. "positive"
    likes: int = Field(default=0, ge=0)
    comments: int = Field(default=0, ge=0)
    shares: int = Field(default=0, ge=0)
    attachments: list = Field(default_factory=list)
    hashtags: str | None = None
    collected_at: datetime | None = None


class XEntryIn(_BaseIn):
    channel: Literal["x"] = Field("x", validation_alias="platform")
    handle: str = Field(..., min_length=1, description="@username")
    author_name: str | None = None
    text: str = Field(..., min_length=1, description="Tweet text")
    tweet_id: str | None = None
    tweet_url: str | None = None
    followers: int | None = Field(default=None, ge=0)
    likes: int = Field(default=0, ge=0)
    reposts: int = Field(default=0, ge=0)
    replies: int = Field(default=0, ge=0)
    views: int | None = Field(default=None, ge=0)


# The request body accepted by POST /api/entries.
EntryIn = Annotated[
    Union[EmailEntryIn, LinkedInEntryIn, XEntryIn],
    Field(discriminator="channel"),
]


# --------------------------------------------------------------------------- #
# Canonical stored record (also the API response model).                       #
# --------------------------------------------------------------------------- #
class Entry(BaseModel):
    id: str
    channel: Channel
    author_handle: str  # email address / linkedin handle / x handle — the "who"
    author_name: str | None = None
    subject: str | None = None  # email only
    content: str  # the message text, normalized across channels
    url: str | None = None  # permalink to the post (linkedin/x); None for email
    external_id: str | None = None  # channel-native id (message-id / tweet id / collector id)
    metadata: dict = Field(default_factory=dict)  # channel-specific extras
    received_at: datetime
    created_at: datetime


# --------------------------------------------------------------------------- #
# Classification (first LLM agent).                                            #
# --------------------------------------------------------------------------- #
class Category(str, Enum):
    SPAM = "SPAM"
    COMPLAINT = "COMPLAINT"
    APPRECIATION = "APPRECIATION"
    NEWS = "NEWS"
    QUERY = "QUERY"
    FEEDBACK = "FEEDBACK"
    LEAD = "LEAD"
    OTHER = "OTHER"


class ClassificationResult(BaseModel):
    """Structured output of the classifier agent (also the OpenAI response schema).

    Note: no numeric range constraints here — OpenAI structured outputs rejects
    ``minimum``/``maximum``. Confidence is clamped to [0, 1] in code instead.
    """

    classification: Category
    confidence: float
    reason: str


class Classification(BaseModel):
    """A stored classification result for an entry (also the API response model)."""

    id: str
    entry_id: str
    classification: Category
    confidence: float
    reason: str
    model: str  # "stub" or the OpenAI model name
    created_at: datetime


# --------------------------------------------------------------------------- #
# Auto-reply (second LLM agent).                                              #
# --------------------------------------------------------------------------- #
class ReplyContext(BaseModel):
    """Everything the reply agent needs to personalize a response."""

    channel: Channel
    author_handle: str
    author_name: str | None = None
    subject: str | None = None
    content: str
    category: Category | None = None  # detected intent, if classified
    classification_reason: str | None = None


class Reply(BaseModel):
    """A stored, generated auto-reply for an entry (also the API response model).

    Replies are composed by an agent but never posted automatically — an operator
    edits (optionally) and posts them with one confirm-gated click. ``posted`` /
    ``post_status`` / ``posted_at`` track whether it has gone out on the channel.
    """

    id: str
    entry_id: str
    message: str
    category: Category | None = None  # classification that informed the reply
    model: str
    created_at: datetime
    posted: bool = False  # has this reply been published on the post's channel?
    post_status: str | None = None  # connector status after posting, or last error
    posted_at: datetime | None = None


class ReplyDraft(BaseModel):
    """Save an operator-edited reply body without posting it."""

    message: str = Field(..., min_length=1)


class PostReplyRequest(BaseModel):
    """Publish a reply on the post's channel. ``message`` overrides the stored text
    (e.g. an operator edit); omit it to post the reply as composed."""

    message: str | None = Field(default=None, min_length=1)


# --------------------------------------------------------------------------- #
# Extraction (third LLM agent).                                               #
# --------------------------------------------------------------------------- #
class Product(str, Enum):
    HEALTH = "Health"
    MOTOR = "Motor"
    TWO_WHEELER = "TwoWheeler"
    OTHER = "Other"


class ExtractionResult(BaseModel):
    """Structured output of the extraction agent (also the OpenAI response schema).

    Nullable fields stay required-but-nullable for OpenAI structured outputs (no defaults).
    """

    insured_name: str | None
    insurer_name: str | None
    product: Product
    policy_no: str | None
    plan_name: str | None
    vehicle_registration_number: str | None


class Extraction(BaseModel):
    """Stored structured details extracted from an entry (also the API response model)."""

    id: str
    entry_id: str
    insured_name: str | None = None
    insurer_name: str | None = None
    product: Product
    policy_no: str | None = None
    plan_name: str | None = None
    vehicle_registration_number: str | None = None
    model: str
    created_at: datetime


# --------------------------------------------------------------------------- #
# Identity resolution (matches an entry against booking reference data).        #
# --------------------------------------------------------------------------- #
class IdentityCandidate(BaseModel):
    """A possible booking match, with its score and which signals matched."""

    customer_id: str | None = None
    lead_id: str | None = None
    insured_name: str | None = None
    product: str | None = None
    insurer: str | None = None
    plan_name: str | None = None
    policy_no: str | None = None
    registration_number: str | None = None
    score: float
    matched_on: list[str]


class IdentityResolutionResult(BaseModel):
    """Output of the resolver agent."""

    identified: bool  # True when a single confident match was found
    confidence: float
    candidates: list[IdentityCandidate]


class IdentityResolution(BaseModel):
    """A stored identity-resolution result for an entry (also the API response model)."""

    id: str
    entry_id: str
    identified: bool
    confidence: float
    candidate_count: int
    candidates: list[IdentityCandidate]
    created_at: datetime


class ManualResolveRequest(BaseModel):
    """Human resolution of an ambiguous identity: either pick a candidate (its
    ``lead_id``) or type booking identifiers we resolve to a ``lead_id`` server-side.
    Resolving runs RCA on the matched lead and flips the case to ``rca_complete``."""

    lead_id: str | None = None
    policy_no: str | None = None
    registration_number: str | None = None
    insured_name: str | None = None
    product: str | None = None

    def has_any(self) -> bool:
        return any(
            (self.lead_id, self.policy_no, self.registration_number, self.insured_name)
        )


# --------------------------------------------------------------------------- #
# RCA — root-cause analysis (agentic, grounded).                              #
# --------------------------------------------------------------------------- #
class RcaEvidence(BaseModel):
    """A human-readable citation for one source ref, built deterministically from the
    fetched source data (never authored by the LLM). ``cited_as`` is what a reader sees,
    e.g. ``"Email — 27 May 2026, 13:05"`` or ``"Ticket PB62761284 (Ticket ID 35729118)"``."""

    ref: str  # the stable machine ref the agent cited (e.g. "email:2026-05-27T13:05")
    source: str  # human source type: Email / Chat / Phone call / Insurer note / Ticket / Ticket log / SOP
    cited_as: str  # the human-readable citation shown next to a claim
    detail: str = ""  # short snippet of what this source says


class RcaEvent(BaseModel):
    date: str | None = None
    description: str
    source_refs: list[str] = Field(default_factory=list)
    evidence: list[RcaEvidence] = Field(default_factory=list)  # attached in code from source_refs


class RcaGap(BaseModel):
    category: str  # Follow-up / SOP Adherence / Communication / Process / Product / Information
    title: str
    detail: str
    source_refs: list[str] = Field(default_factory=list)
    evidence: list[RcaEvidence] = Field(default_factory=list)  # attached in code from source_refs


class RcaActionItems(BaseModel):
    product: list[str] = Field(default_factory=list)
    process: list[str] = Field(default_factory=list)
    bd_team: list[str] = Field(default_factory=list)
    communications: list[str] = Field(default_factory=list)


class RcaResult(BaseModel):
    """Structured RCA (also the OpenAI synthesis response schema)."""

    issue_type: str | None = None
    sub_issue_type: str | None = None
    insurer: str | None = None
    case_summary: str
    events: list[RcaEvent] = Field(default_factory=list)
    identified_gaps: list[RcaGap] = Field(default_factory=list)
    action_items: RcaActionItems = Field(default_factory=RcaActionItems)
    current_standing: str = ""
    root_cause: str = ""
    confidence: float = 0.0
    sources_used: list[str] = Field(default_factory=list)


class RcaAnalysis(BaseModel):
    """A stored RCA for a lead/entry (also the API response model)."""

    id: str
    entry_id: str | None = None
    lead_id: str
    result: RcaResult
    model: str
    created_at: datetime


# --------------------------------------------------------------------------- #
# Pipeline orchestration (LangGraph).                                          #
# --------------------------------------------------------------------------- #
class Outcome(str, Enum):
    DUPLICATE = "duplicate"            # stopped at the dedup node
    DROPPED = "dropped"                # spam / news — no action taken
    REPLIED = "replied"                # appreciation / feedback / lead — auto-replied
    RESOLVED = "resolved"              # identified but no lead_id to analyze
    RCA_COMPLETE = "rca_complete"      # identified — root-cause analysis produced
    INFO_REQUESTED = "info_requested"  # identity unclear (conf <= 0.3) — auto-asked for details
    NEEDS_HUMAN = "needs_human"        # identity ambiguous (not identified, conf > 0.3) — human review
    PENDING = "pending"                # fallback / not yet handled


class PipelineResult(BaseModel):
    """What the pipeline did with one inbound entry."""

    outcome: Outcome
    is_duplicate: bool
    entry: Entry
    classification: Classification | None = None
    reply: Reply | None = None
    extraction: Extraction | None = None
    resolution: IdentityResolution | None = None
    rca: RcaAnalysis | None = None


# --------------------------------------------------------------------------- #
# UI projections: trace, case rows/detail, analytics.                          #
# --------------------------------------------------------------------------- #
class TraceEvent(BaseModel):
    node: str
    status: str
    summary: str
    data: dict = Field(default_factory=dict)


class RunTrace(BaseModel):
    run_id: str
    entry_id: str
    outcome: str
    started_at: datetime
    events: list[TraceEvent] = Field(default_factory=list)


class CaseRow(BaseModel):
    """A row in the case list / dashboard feed (entry core + pipeline projection)."""

    id: str
    channel: Channel
    author_handle: str
    author_name: str | None = None
    content: str
    created_at: datetime
    category: Category | None = None
    outcome: str | None = None
    priority_score: int | None = None
    priority_band: str | None = None
    insurer: str | None = None
    product: str | None = None
    identified: bool | None = None
    has_rca: bool = False


class CaseDetail(BaseModel):
    """Everything about one entry, for the case-detail page (one fetch)."""

    entry: Entry
    priority_score: int | None = None
    priority_band: str | None = None
    classification: Classification | None = None
    reply: Reply | None = None
    extraction: Extraction | None = None
    resolution: IdentityResolution | None = None
    rca: RcaAnalysis | None = None
    trace: RunTrace | None = None


class AnalyticsSummary(BaseModel):
    total: int
    by_category: dict[str, int]
    by_outcome: dict[str, int]
    by_channel: dict[str, int]
    by_band: dict[str, int]
    by_product: dict[str, int]
    by_insurer: dict[str, int]
    reply_rate: float
    identified_rate: float
    rca_count: int
    critical: int


class TimeseriesPoint(BaseModel):
    day: str
    total: int
    by_category: dict[str, int]


# --------------------------------------------------------------------------- #
# Source connector — scrape→ingest, post lookup, reply on channel.             #
# These mirror the standalone connector services (collector/metrics/comment).  #
# --------------------------------------------------------------------------- #
class ConnectorStatus(BaseModel):
    name: str  # collector | metrics | comment
    url: str
    reachable: bool
    detail: str = ""


class ScrapeRequest(BaseModel):
    source: str = "linkedin"  # "linkedin" | "twitter"
    terms: list[str] | None = None
    max_age_minutes: int | None = None
    store: bool = True  # also persist to the connector's own DB


class ScrapeOutcome(BaseModel):
    """One scraped post after it ran through the graph (or failed to)."""

    entry_id: str | None = None
    author: str | None = None
    channel: str | None = None
    category: str | None = None
    outcome: str | None = None
    url: str | None = None
    duplicate: bool = False
    error: str | None = None


class ScrapeRun(BaseModel):
    """Live status of a background scrape→ingest job."""

    run_id: str
    status: Literal["running", "done", "error"] = "running"
    source: str
    collected: int = 0
    ingested: int = 0
    outcomes: list[ScrapeOutcome] = Field(default_factory=list)
    error: str | None = None
    started_at: datetime
    finished_at: datetime | None = None


class LookupResult(BaseModel):
    platform: str | None = None
    post_url: str
    likes: int | None = None
    comments: int | None = None


class ReplyRequest(BaseModel):
    post_url: str
    message: str = Field(..., min_length=1)
    platform: str | None = None  # inferred from the URL if omitted


class ReplyResult(BaseModel):
    platform: str | None = None
    post_url: str
    message: str | None = None
    status: str


def normalize(payload: EmailEntryIn | LinkedInEntryIn | XEntryIn) -> Entry:
    """Fold any channel payload into the canonical :class:`Entry`."""
    now = _now()
    new_id = uuid.uuid4().hex

    if isinstance(payload, EmailEntryIn):
        return Entry(
            id=new_id,
            channel=Channel.EMAIL,
            author_handle=payload.from_address,
            author_name=None,
            subject=payload.subject,
            content=payload.body,
            url=None,
            external_id=payload.message_id,
            metadata={"to_addresses": payload.to_addresses, "cc": payload.cc},
            received_at=payload.received_at or now,
            created_at=now,
        )

    if isinstance(payload, LinkedInEntryIn):
        return Entry(
            id=new_id,
            channel=Channel.LINKEDIN,
            author_handle=payload.author_handle or payload.author_name,
            author_name=payload.author_name,
            subject=None,
            content=payload.text,
            url=payload.post_url,
            external_id=payload.id,
            metadata={
                "author_url": payload.author_url,
                "followers": payload.followers,
                "posted_at": payload.posted_at,
                "pb_mention_type": payload.pb_mention_type,
                "pb_tagged": payload.pb_tagged,
                "pb_mentioned": payload.pb_mentioned,
                "category": payload.category,
                "sentiment": payload.sentiment,
                "hashtags": payload.hashtags,
                "attachments": payload.attachments,
                "engagement": {
                    "likes": payload.likes,
                    "comments": payload.comments,
                    "shares": payload.shares,
                },
            },
            received_at=payload.collected_at or now,
            created_at=now,
        )

    # XEntryIn
    return Entry(
        id=new_id,
        channel=Channel.X,
        author_handle=payload.handle,
        author_name=payload.author_name,
        subject=None,
        content=payload.text,
        url=payload.tweet_url,
        external_id=payload.tweet_id,
        metadata={
            "followers": payload.followers,
            "engagement": {
                "likes": payload.likes,
                "reposts": payload.reposts,
                "replies": payload.replies,
                "views": payload.views,
            },
        },
        received_at=payload.received_at or now,
        created_at=now,
    )
