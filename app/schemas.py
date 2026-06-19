"""Canonical Pydantic schemas — the contract every node and the UI depend on.

Base shapes are from IMPLEMENTATION.md §6.1, kept field-compatible. Additions for
this build: SubIssueType, Sentiment, TriageResult, star_rating, the second-factor
identity fields, and draft_reply. LLM-boundary ("wire") models live with their nodes.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


# ── Enums ────────────────────────────────────────────────────────────────────
class Product(str, Enum):
    HEALTH = "health"
    MOTOR = "motor"
    TERM = "term"
    INVEST = "invest"
    TRAVEL = "travel"
    UNKNOWN = "unknown"


class IssueType(str, Enum):
    CLAIM_DELAY = "claim_delay"
    CLAIM_DENIAL = "claim_denial"
    REFUND = "refund"
    ISSUANCE = "issuance"
    CASHLESS = "cashless"
    MIS_SELLING = "mis_selling"
    OTHER = "other"


class SubIssueType(str, Enum):
    # claims
    CLAIM_INTIMATION_DELAY = "claim_intimation_delay"
    CLAIM_DOC_PENDING = "claim_doc_pending"
    # cashless
    CASHLESS_DENIAL = "cashless_denial"
    CASHLESS_DELAY = "cashless_delay"
    # reimbursement
    REIMBURSEMENT_DELAY = "reimbursement_delay"
    REIMBURSEMENT_SHORTPAY = "reimbursement_shortpay"
    # refund / cancellation
    REFUND_DELAY = "refund_delay"
    CANCELLATION = "cancellation"
    # issuance
    ISSUANCE_TAT = "issuance_tat"
    POLICY_NOT_RECEIVED = "policy_not_received"
    # grievance / mis-selling
    GRIEVANCE_REPUDIATION = "grievance_repudiation"
    MIS_SELLING = "mis_selling"
    OTHER = "other"


class Sentiment(str, Enum):
    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"


class Platform(str, Enum):
    TWITTER = "twitter"
    INSTAGRAM = "instagram"
    FACEBOOK = "facebook"
    YOUTUBE = "youtube"
    REDDIT = "reddit"
    LINKEDIN = "linkedin"
    APP_STORE = "app_store"
    PLAY_STORE = "play_store"
    OTHER = "other"


# ── Social intake (manual entry) ─────────────────────────────────────────────
class Attachment(BaseModel):
    kind: str = "image"  # image | video | link
    url: str = ""
    caption: str = ""


class SocialComment(BaseModel):
    author: str = ""
    text: str = ""
    likes: int = 0


class Engagement(BaseModel):
    """One observation of a post's public engagement counters."""
    likes: int = 0
    comments: int = 0
    shares: int = 0  # reshares / reposts / retweets / quote-posts
    views: int = 0
    captured_at: datetime | None = None  # when this snapshot was observed

    def total(self) -> int:
        # Weighted "interaction" volume — a reshare is worth more reach than a like.
        return self.likes + 3 * self.comments + 5 * self.shares + max(0, self.views) // 100


class SocialPost(BaseModel):
    """Raw manual-intake record describing one social post and its first engagement read.

    No external API: an operator pastes the post URL and the visible fields. `raw_paste`
    is an optional free-text dump (the post + a few comments) that the LLM structures.
    """
    post_url: str = ""
    platform: Platform = Platform.OTHER
    author_handle: str | None = None
    author_name: str | None = None
    author_followers: int | None = None
    content: str = ""
    attachments: list[Attachment] = Field(default_factory=list)
    top_comments: list[SocialComment] = Field(default_factory=list)
    engagement: Engagement = Field(default_factory=Engagement)
    posted_at: datetime | None = None
    lang: str = "en"
    raw_paste: str = ""


# ── Core records ─────────────────────────────────────────────────────────────
class ExtractedIdentifier(BaseModel):
    kind: str  # policy | claim | pb_ticket | phone | email | vehicle | member | ref | insurer_tag
    value: str
    confidence: float


class CanonicalMention(BaseModel):
    mention_id: str
    source: str  # twitter | mobile_app | ios_app | email | ...
    sub_source: str = ""
    author_handle: str | None = None
    author_name: str | None = None
    is_placeholder: bool = False
    text: str = ""
    lang: str = "en"
    created_at: datetime
    sentiment: str = "neutral"  # raw platform sentiment (weak prior)
    star_rating: int | None = None
    extracted_identifiers: list[ExtractedIdentifier] = Field(default_factory=list)
    weak_label: str | None = None  # source `Classifications` value, kept for eval
    raw: dict = Field(default_factory=dict)


class TriageResult(BaseModel):
    workable: bool
    product: Product = Product.UNKNOWN
    issue_type: IssueType = IssueType.OTHER
    sub_issue_type: SubIssueType = SubIssueType.OTHER
    sentiment: Sentiment = Sentiment.NEUTRAL
    severity: int = Field(ge=1, le=5, default=3)
    dismissal_reason: str | None = None
    weak_label: str | None = None
    rationale: str = ""


class IdentityResolution(BaseModel):
    tier: int = 0  # 1 deterministic | 2 fuzzy | 3 vector | 0 unresolved
    customer_id: str | None = None
    verified: bool = False  # 2nd-factor confirmed — gate before any PII read
    candidates: list[str] = Field(default_factory=list)
    needs_request: bool = False  # triggers ask-and-rematch
    second_factor_kind: str | None = None  # policy_last4 | dob | registered_phone
    awaiting_identifier: bool = False


class Evidence(BaseModel):
    evidence_id: str  # stable, citable, e.g. "EV-claim-3021434-intimation_date"
    source_system: str  # claim_service | policy_service | sop_store | ...
    field: str
    value: str
    fetched_at: datetime


class CausalClaim(BaseModel):
    statement: str
    cites: list[str] = Field(default_factory=list)  # evidence_ids — non-empty or critic rejects
    sop_step: str | None = None


class RCAVerdict(BaseModel):
    case_id: str
    root_cause: str = ""
    causal_chain: list[CausalClaim] = Field(default_factory=list)
    fault: str = ""  # owning team/product | customer | insurer | external
    proposed_owner: str = ""
    confidence: float = 0.0
    status: str = "DRAFT"  # DRAFT | INCONCLUSIVE | APPROVED | POSTED | REJECTED
    is_grievance: bool = False
    draft_reply: str = ""
