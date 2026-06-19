"""Compose the public reply (or the reviewer's suggested reply). Deterministic template with an
optional OpenAI rewrite — grounded strictly in the verdict's root cause + owner, no invented facts.
"""
from __future__ import annotations

from pydantic import BaseModel

from app.config import settings
from app.judgment.routing import channel_posture
from app.llm.structured import call_structured


def _deterministic(state: dict) -> str:
    v = state.get("verdict", {})
    owner = v.get("proposed_owner") or "our team"
    rc = v.get("root_cause", "")
    if state.get("route") == "auto_post":
        return ("Hi — thanks for reaching out, and apologies for the trouble. We've reviewed your "
                f"case and identified the issue: {rc} We've routed it to {owner} and will update you "
                "shortly with a resolution.")
    return (f"[Suggested reply — pending human approval] Root cause: {rc} Owner: {owner}. "
            "Held for review per the governance gate.")


class _DraftWire(BaseModel):
    reply: str


# ── outreach when blocked on identity ────────────────────────────────────────
# Human-readable phrasing for the second factor we need the customer to share.
_KIND_PHRASE = {
    "registered_phone": "your registered mobile number",
    "policy_last4": "the last 4 digits of your policy / application number",
    "dob": "your date of birth",
    "registered_email": "your registered email",
}


def _identifier_request_base(source: str, kind: str) -> str:
    """Deterministic, channel-aware outreach asking the customer for an identifier.

    Never asks for PII in the clear on a public channel — there it asks the customer to
    move to a private DM first. `channel_posture` drives the tone.
    """
    ask = _KIND_PHRASE.get(kind, "a registered identifier (phone, policy number or email)")
    posture = channel_posture(source)
    public = source in ("twitter", "facebook", "instagram", "linkedin", "youtube")
    if public or posture == "public_review_if_risky":
        return ("Hi — thanks for reaching out, and sorry for the trouble. We'd like to look into "
                "this for you. Could you please send us a direct message with your registered "
                "mobile number or policy number so we can pull up your case securely? "
                "Please don't share these details publicly on this thread.")
    if posture == "acknowledge_and_request":
        return ("Hi — thanks for flagging this, and apologies for the experience. So we can locate "
                f"your account and resolve it quickly, please share {ask} with us here.")
    # email / private_direct / default
    return ("Hi — thank you for getting in touch, and apologies for the inconvenience. To verify "
            f"your account and review your case, could you please reply with {ask}?")


async def compose_identifier_request(state: dict, kind: str, candidates: list[str] | None = None) -> str:
    """Suggested customer-facing outreach for an `awaiting_identifier` pause.

    Deterministic base (offline-safe); optionally polished by the LLM. Mirrors compose_draft:
    never fails — any LLM error falls back to the template.
    """
    source = state.get("mention", {}).get("source", "")
    base = _identifier_request_base(source, kind)
    if not settings.has_openai:
        return base
    try:
        public = source in ("twitter", "facebook", "instagram", "linkedin", "youtube")
        sys = ("Write a short, warm, on-brand PUBLIC-or-DM message (<=55 words) from PolicyBazaar "
               "asking a customer to share an identifier so we can locate their case. Be empathetic, "
               "non-robotic, no placeholders, do NOT admit liability. "
               + ("This is a PUBLIC channel: ask them to move to a direct message and do NOT ask "
                  "them to post any policy number, phone or PII in public." if public
                  else f"Ask them to share {_KIND_PHRASE.get(kind, 'a registered identifier')}."))
        user = f"channel: {source}\nrequested_kind: {kind}\nknown_candidates: {len(candidates or [])}"
        wire = await call_structured(
            _DraftWire,
            [{"role": "system", "content": sys}, {"role": "user", "content": user}],
            model=settings.model_reason,
        )
        return wire.reply or base
    except Exception:  # noqa: BLE001 — never fail the outreach draft on an LLM error
        return base


async def compose_draft(state: dict) -> str:
    base = _deterministic(state)
    if not settings.has_openai or state.get("route") not in ("auto_post", "escalate"):
        return base
    try:
        v = state.get("verdict", {})
        sys = ("Write a concise, empathetic, on-brand PUBLIC reply (<=60 words) from PolicyBazaar "
               "to a customer complaint. Be specific about the action taken; do NOT admit legal "
               "liability; do NOT invent facts beyond the provided root cause and owner; no placeholders.")
        user = (f"root_cause: {v.get('root_cause')}\nproposed_owner: {v.get('proposed_owner')}\n"
                f"channel: {state.get('mention', {}).get('source')}\nroute: {state.get('route')}")
        wire = await call_structured(
            _DraftWire,
            [{"role": "system", "content": sys}, {"role": "user", "content": user}],
            model=settings.model_reason,
        )
        return wire.reply or base
    except Exception:  # noqa: BLE001
        return base
