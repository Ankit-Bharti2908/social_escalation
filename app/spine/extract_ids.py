"""Precision-gated identifier extraction from free text + the structured Contact Number.

A false hard key -> wrong customer -> potential PII leak, so we gate hard: the structured
Contact Number is the trusted phone source (0.95); free-text guesses get low confidence and
require keyword anchors (the word "claim"/"policy" must precede the number) so marketing copy
like "@Rs. 373/Month" or "5 Lac plan" does not become a fake identifier.
"""
from __future__ import annotations

import re

from app.schemas import ExtractedIdentifier

# Indian mobile: optional +91, then [6-9] + 9 digits, not embedded in a longer number.
PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[\-\s]?)?([6-9]\d{9})(?!\d)")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
# Keyword-anchored — precision over recall (clean IDs are rare in social text).
# Numbers only after the anchor word — policy/claim/ticket IDs are numeric in this domain,
# and digit-gating kills brand false-positives like "PolicyBazaar" -> "Bazaar".
CLAIM_RE = re.compile(r"(?:claim|clm)\s*(?:no\.?|number|#|id)?\s*[:#\-]?\s*(\d{6,12})", re.I)
POLICY_RE = re.compile(r"(?:policy|pol(?:icy)?|plcy)\s*(?:no\.?|number|#|id)?\s*[:#\-]?\s*(\d{6,15})", re.I)
PB_TICKET_RE = re.compile(r"(?:ticket|ref(?:erence)?|complaint)\s*(?:no\.?|number|#|id)?\s*[:#\-]?\s*(\d{5,12})", re.I)
# Partner-insurer @handles (feeds the risk tripwire / feasibility). Brand-owned @policybazaar excluded.
INSURER_TAG_RE = re.compile(
    r"@(\w*(?:hdfcergo|hdfc|icici|tataaig|tata|bajaj|starhealth|star|nivabupa|niva|"
    r"carehealth|care|maxlife|max|sbi|reliance|adityabirla|birla|kotak|godigit|digit|"
    r"acko|manipalcigna|cigna|future|generali|royalsundaram|liberty)\w*)",
    re.I,
)
# No trailing boundary so handles like "@IRDAIOfficial" still match "irdai".
REGULATOR_RE = re.compile(r"\b(irdai|ombudsman|insurance\s+regulator)", re.I)

PLACEHOLDER_NAMES = {
    "facebook user", "a facebook user", "instagram user", "private", "linkedin user",
    "linkedin member", "guest", "anonymous", "user", "youtube user",
}


def looks_placeholder(name: str | None, handle: str | None) -> bool:
    if not name and not handle:
        return True
    if name and name.strip().lower() in PLACEHOLDER_NAMES:
        return True
    return False


def extract_identifiers(text: str | None, contact_number: str | None = None) -> list[ExtractedIdentifier]:
    out: list[ExtractedIdentifier] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, value: str, conf: float) -> None:
        value = (value or "").strip()
        key = (kind, value.lower())
        if value and key not in seen:
            seen.add(key)
            out.append(ExtractedIdentifier(kind=kind, value=value, confidence=conf))

    # Structured phone — most trusted hard key.
    if contact_number:
        digits = re.sub(r"\D", "", str(contact_number))
        if len(digits) >= 10:
            add("phone", digits[-10:], 0.95)

    text = text or ""
    for m in CLAIM_RE.finditer(text):
        add("claim", m.group(1), 0.7)
    for m in POLICY_RE.finditer(text):
        add("policy", m.group(1), 0.45)
    for m in PB_TICKET_RE.finditer(text):
        add("pb_ticket", m.group(1), 0.4)
    for m in EMAIL_RE.finditer(text):
        add("email", m.group(0), 0.85)
    for m in PHONE_RE.finditer(text):
        add("phone", m.group(1), 0.65)
    for m in INSURER_TAG_RE.finditer(text):
        add("insurer_tag", m.group(1).lower(), 0.6)
    reg = REGULATOR_RE.search(text)
    if reg:
        add("regulator", reg.group(1).lower(), 0.9)

    return out
