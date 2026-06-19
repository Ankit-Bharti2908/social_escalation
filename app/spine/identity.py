"""Identity resolution (IMPLEMENTATION.md §4.3) against the mock CRM in SQLite.

Tier 1 (deterministic): exact hard-key lookup -> resolved + verified.
Tier 2 (fuzzy): rapidfuzz name/handle match. NEVER returns a customer on a fuzzy match
alone — even a unique candidate stays unverified and needs a second factor before any PII
read; 0 or many candidates -> ask-and-rematch. Tier 3 (vector) is deferred.

The PII gate is structural, not by convention: resolve() never sets verified=True for a
fuzzy match, and get_customer() — the only reader of a customer row — asserts verified.
"""
from __future__ import annotations

import re
import sqlite3

from rapidfuzz import fuzz, process

from app.config import settings
from app.schemas import CanonicalMention, IdentityResolution

FUZZY_THRESHOLD = 88
HARD_ORDER = ("claim", "policy", "pb_ticket", "email", "phone")  # case-level keys first (gold)


class IdentityNotVerified(PermissionError):
    """Raised if a customer record is read without second-factor verification."""


def _conn(path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or settings.identity_db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _norm_name(s: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", "", (s or "").lower())).strip()


def _digits(s: str | None) -> str:
    return re.sub(r"\D", "", s or "")


# ── Tier 1: deterministic hard-key lookup ────────────────────────────────────
def _lookup_hard(conn: sqlite3.Connection, kind: str, value: str) -> str | None:
    v = (value or "").strip()
    if not v:
        return None
    if kind == "phone":
        r = conn.execute("SELECT customer_id FROM customers WHERE phone=?",
                         (_digits(v)[-10:],)).fetchone()
    elif kind == "email":
        r = conn.execute("SELECT customer_id FROM customers WHERE lower(email)=?",
                         (v.lower(),)).fetchone()
    elif kind == "claim":
        r = conn.execute("SELECT customer_id FROM claims WHERE claim_id=?", (v,)).fetchone()
    elif kind == "policy":
        r = conn.execute(
            "SELECT customer_id FROM policies WHERE policy_id=? OR application_id=? OR application_id=?",
            (v, v, f"APP-{v}")).fetchone()
    elif kind == "pb_ticket":
        r = conn.execute("SELECT customer_id FROM tickets WHERE ticket_id=?", (v,)).fetchone()
    else:
        r = None
    return r["customer_id"] if r else None


def tier1(mention: CanonicalMention, conn: sqlite3.Connection) -> IdentityResolution | None:
    idents = sorted(mention.extracted_identifiers, key=lambda i: -i.confidence)
    for kind in HARD_ORDER:
        for ident in idents:
            if ident.kind == kind and ident.confidence >= 0.5:
                cid = _lookup_hard(conn, kind, ident.value)
                if cid:
                    return IdentityResolution(tier=1, customer_id=cid, verified=True)
    return None


# ── Tier 2: fuzzy name/handle (never auto-resolves PII) ──────────────────────
def tier2(mention: CanonicalMention, conn: sqlite3.Connection) -> IdentityResolution:
    name = mention.author_name or mention.author_handle or ""
    norm = _norm_name(name)
    if not norm:
        return IdentityResolution(tier=0, needs_request=True, second_factor_kind="registered_phone")

    rows = conn.execute("SELECT customer_id, name_norm FROM customers").fetchall()
    choices = {r["customer_id"]: r["name_norm"] for r in rows}
    matches = process.extract(norm, choices, scorer=fuzz.token_sort_ratio,
                              score_cutoff=FUZZY_THRESHOLD, limit=6)
    candidates = [key for (_value, _score, key) in matches]

    if not candidates:
        return IdentityResolution(tier=0, candidates=[], needs_request=True,
                                  second_factor_kind="registered_phone")
    # 1 OR many: identical handling — a fuzzy hit is never enough to read PII.
    return IdentityResolution(
        tier=2, candidates=candidates, verified=False, needs_request=True,
        second_factor_kind="policy_last4" if len(candidates) == 1 else "registered_phone",
    )


def resolve(mention: CanonicalMention, conn: sqlite3.Connection | None = None) -> IdentityResolution:
    own = conn is None
    conn = conn or _conn()
    try:
        return tier1(mention, conn) or tier2(mention, conn)
    finally:
        if own:
            conn.close()


# ── Second-factor verification + ask-and-rematch ─────────────────────────────
def verify_second_factor(conn, candidate_id: str, kind: str, value: str) -> bool:
    cust = conn.execute("SELECT * FROM customers WHERE customer_id=?", (candidate_id,)).fetchone()
    if not cust:
        return False
    v = (value or "").strip().lower()
    if kind == "registered_phone":
        return bool(v) and _digits(v)[-10:] == (cust["phone"] or "")
    if kind == "dob":
        return bool(v) and v == (cust["dob"] or "").lower()
    if kind == "policy_last4":
        last4 = _digits(v)[-4:]
        if not last4:
            return False
        pols = conn.execute(
            "SELECT policy_id, application_id FROM policies WHERE customer_id=?",
            (candidate_id,)).fetchall()
        for p in pols:
            for pid in (p["policy_id"], p["application_id"]):
                if pid and _digits(pid)[-4:] == last4:
                    return True
        return False
    return False


def _resolve_raw(conn, value: str) -> tuple[str | None, str | None]:
    for kind in ("phone", "email", "claim", "policy", "pb_ticket"):
        cid = _lookup_hard(conn, kind, value)
        if cid:
            return cid, kind
    return None, None


def rematch(
    mention: CanonicalMention,
    reply: dict,
    candidates: list[str] | None = None,
    conn: sqlite3.Connection | None = None,
) -> IdentityResolution:
    """Resume identity after the customer/reviewer replies.

    reply may carry: {"identifier": "<phone/policy/claim/email>"} (-> Tier-1 verified), or
    {"second_factor": "<value>", "second_factor_kind": "..."} matched against prior candidates.
    """
    own = conn is None
    conn = conn or _conn()
    candidates = candidates or []
    try:
        ident_val = (reply or {}).get("identifier")
        if ident_val:
            cid, _kind = _resolve_raw(conn, str(ident_val))
            if cid:
                return IdentityResolution(tier=1, customer_id=cid, verified=True)

        sf_val = (reply or {}).get("second_factor")
        sf_kind = (reply or {}).get("second_factor_kind") or "registered_phone"
        if sf_val and candidates:
            for cand in candidates:
                if verify_second_factor(conn, cand, sf_kind, str(sf_val)):
                    return IdentityResolution(tier=2, customer_id=cand, verified=True,
                                              candidates=candidates, second_factor_kind=sf_kind)

        return IdentityResolution(tier=0, candidates=candidates, needs_request=True,
                                  second_factor_kind="registered_phone")
    finally:
        if own:
            conn.close()


# ── Manual reviewer override (human-asserted identity) ───────────────────────
def infer_kind(value: str) -> str:
    """Best-effort identifier kind for a manually-entered value (for mention injection)."""
    v = (value or "").strip()
    if "@" in v:
        return "email"
    digits = _digits(v)
    if v.isdigit() or (digits and digits == re.sub(r"\s", "", v)):
        if len(digits) >= 10:
            return "phone"
        return "claim"  # short all-digit id — treat as a claim/policy number
    return "ref"


def manual_resolution(value: str, db_result: IdentityResolution | None) -> IdentityResolution:
    """Resolve a reviewer-supplied identifier, trusting the human if the mock CRM has no match.

    If `db_result` resolved a customer, use it (Tier-1, DB-backed). Otherwise the reviewer is
    asserting identity manually — return a verified Tier-2 resolution against a synthetic
    `MANUAL-<value>` customer so RCA proceeds; grounding/HITL still gate the verdict.
    """
    if db_result and db_result.customer_id and db_result.verified:
        return db_result
    v = (value or "").strip()
    return IdentityResolution(tier=2, customer_id=f"MANUAL-{v}", verified=True)


# ── PII gate ─────────────────────────────────────────────────────────────────
def get_customer(identity: IdentityResolution, conn: sqlite3.Connection | None = None) -> dict:
    """The ONLY reader of a customer row. Refuses unless second-factor verified."""
    if not (identity.customer_id and identity.verified):
        raise IdentityNotVerified("PII read blocked: identity is not second-factor verified")
    own = conn is None
    conn = conn or _conn()
    try:
        row = conn.execute("SELECT * FROM customers WHERE customer_id=?",
                           (identity.customer_id,)).fetchone()
        return dict(row) if row else {}
    finally:
        if own:
            conn.close()
