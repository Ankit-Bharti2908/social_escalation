"""Identity resolution: match an entry against the booking reference data.

Deterministic matcher (no LLM) — matching policy numbers, registration numbers, and names
is exact/fuzzy data work. It combines the extracted policy details with the entry's author
data, tries every available signal against the indexed bookings table, scores each
candidate, and reports whether we have a confident single match plus the candidate list.
"""
from __future__ import annotations

import difflib

from . import bookings
from .schemas import Entry, Extraction, IdentityCandidate, IdentityResolutionResult, Product

# Signal weights (summed per candidate, capped at 1.0).
_W_POLICY = 0.6
_W_REGNO = 0.5
_W_INSURED = 0.3
_W_INSURED_FUZZY = 0.2
_W_AUTHOR = 0.25
_W_AUTHOR_FUZZY = 0.15
_W_PRODUCT = 0.1
_W_INSURER = 0.1
_W_PLAN = 0.05

_FUZZY_THRESHOLD = 0.88
_CONFIDENT_SCORE = 0.6


def _fuzzy(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def resolve(extraction: Extraction | None, entry: Entry) -> IdentityResolutionResult:
    pol = bookings.norm_id(extraction.policy_no) if extraction else ""
    reg = bookings.norm_id(extraction.vehicle_registration_number) if extraction else ""
    insured_n = bookings.norm_name(extraction.insured_name) if extraction and extraction.insured_name else ""
    insurer = bookings.norm_name(extraction.insurer_name) if extraction and extraction.insurer_name else ""
    plan = bookings.norm_name(extraction.plan_name) if extraction and extraction.plan_name else ""
    product = extraction.product.value if extraction and extraction.product else None
    # "Other" means unknown — don't use it to filter out namesakes by product.
    product_filter = product if product and product != Product.OTHER.value else None
    author_n = bookings.norm_name(entry.author_name) if entry.author_name else ""

    pol_rows = bookings.by_policy(pol)
    reg_rows = bookings.by_regno(reg)

    # Gather unique candidate rows from every available signal.
    rows: dict = {}

    def add(found: list[dict]) -> None:
        for r in found:
            rows[(r.get("customer_id"), r.get("policy_no"))] = r

    add(pol_rows)
    add(reg_rows)
    for name in {n for n in (insured_n, author_n) if n}:
        add(bookings.by_name(name, product=product_filter))

    scored: list[IdentityCandidate] = []
    for r in rows.values():
        score = 0.0
        matched: list[str] = []
        rname = bookings.norm_name(r.get("insured_name"))

        if pol and bookings.norm_id(r.get("policy_no")) == pol:
            score += _W_POLICY
            matched.append("policy_no")
        if reg and bookings.norm_id(r.get("registration_number")) == reg:
            score += _W_REGNO
            matched.append("registration_number")
        if insured_n:
            if rname == insured_n:
                score += _W_INSURED
                matched.append("insured_name")
            elif _fuzzy(rname, insured_n) >= _FUZZY_THRESHOLD:
                score += _W_INSURED_FUZZY
                matched.append("insured_name~")
        if author_n:
            if rname == author_n:
                score += _W_AUTHOR
                matched.append("author_name")
            elif _fuzzy(rname, author_n) >= _FUZZY_THRESHOLD:
                score += _W_AUTHOR_FUZZY
                matched.append("author_name~")
        if product and (r.get("product") or "").lower() == product.lower():
            score += _W_PRODUCT
            matched.append("product")
        r_insurer = bookings.norm_name(r.get("insurer"))
        if insurer and r_insurer and (insurer in r_insurer or r_insurer in insurer):
            score += _W_INSURER
            matched.append("insurer")
        r_plan = bookings.norm_name(r.get("plan_name"))
        if plan and r_plan and (plan in r_plan or r_plan in plan):
            score += _W_PLAN
            matched.append("plan_name")

        if matched:
            scored.append(
                IdentityCandidate(
                    customer_id=r.get("customer_id"),
                    lead_id=r.get("lead_id"),
                    insured_name=r.get("insured_name"),
                    product=r.get("product"),
                    insurer=r.get("insurer"),
                    plan_name=r.get("plan_name"),
                    policy_no=r.get("policy_no"),
                    registration_number=r.get("registration_number"),
                    score=round(min(score, 1.0), 3),
                    matched_on=matched,
                )
            )

    scored.sort(key=lambda c: c.score, reverse=True)
    top = scored[:10]

    identified = False
    confidence = top[0].score if top else 0.0
    if top:
        strong_unique = (
            ("policy_no" in top[0].matched_on and len(pol_rows) == 1)
            or ("registration_number" in top[0].matched_on and len(reg_rows) == 1)
        )
        if strong_unique:
            identified = True
            confidence = max(confidence, 0.9)
        elif top[0].score >= _CONFIDENT_SCORE and (
            len(top) == 1 or top[0].score - top[1].score >= 0.2
        ):
            identified = True

    return IdentityResolutionResult(
        identified=identified,
        confidence=round(confidence, 3),
        candidates=top,
    )
