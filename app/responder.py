"""Second LLM agent: synthesize a personalized auto-reply for an entry.

Given context about the inbound message (channel, author, content, subject, and the
detected intent), it produces a single ready-to-send reply. LLM-only — requires
OPENAI_API_KEY. Like the classifier, it's a plain callable and doesn't care how it's
triggered.
"""
from __future__ import annotations

from . import llm
from .config import settings
from .schemas import ReplyContext

SYSTEM_PROMPT = """You are a customer-care assistant for an insurance company. Write ONE \
ready-to-send, personalized reply to the customer's message below. It will be posted as an \
automatic response, so it must be complete and self-contained.

Guidelines:
- Greet the person by name if a real name is available; otherwise use a warm, generic greeting.
- Acknowledge their specific situation, referencing concrete details from their message.
- Match the tone to the detected intent: for a complaint, be empathetic, apologize, and assure \
them it is being looked into; for appreciation, be warm and thankful; for a query, be helpful \
and outline next steps; for a sales lead, be friendly and inviting; for feedback, thank them.
- Keep it concise and appropriate to the channel: very short (1-2 sentences, no formal \
salutation) for x; a brief friendly paragraph for linkedin; a short note with a greeting and \
sign-off for email.
- Do NOT invent specifics (claim numbers, dates, amounts, policy terms) that are not provided, \
and do not make promises you cannot keep.
- Sign off as {company_name}.

Return only the reply text, with no preamble or surrounding quotation marks."""


def _format_context(c: ReplyContext) -> str:
    lines = [
        f"Channel: {c.channel.value}",
        f"From: {c.author_name or c.author_handle}",
    ]
    if c.subject:
        lines.append(f"Subject: {c.subject}")
    if c.category is not None:
        lines.append(f"Detected intent: {c.category.value}")
    if c.classification_reason:
        lines.append(f"Intent note: {c.classification_reason}")
    lines += ["", "Customer message:", c.content]
    return "\n".join(lines)


def synthesize_reply(context: ReplyContext) -> tuple[str, str]:
    """Generate a personalized reply. Returns ``(message, model_label)``."""
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set; cannot synthesize reply")
    completion = llm.get_client().chat.completions.create(
        model=settings.openai_model,
        temperature=0.4,
        messages=[
            {
                "role": "system",
                "content": SYSTEM_PROMPT.format(company_name=settings.company_name),
            },
            {"role": "user", "content": _format_context(context)},
        ],
    )
    message = (completion.choices[0].message.content or "").strip()
    if not message:
        raise RuntimeError("reply synthesis returned an empty message")
    return message, settings.openai_model


DETAIL_REQUEST_PROMPT = """You are a customer-care assistant for an insurance company. We \
received the customer's message below but could NOT confidently identify their policy or \
account in our records. Write ONE short, polite, channel-appropriate reply that:

- briefly acknowledges their message with empathy,
- says we'd like to help and need a few details to locate their policy,
- asks them to share: the policy number, the name the policy is held under, the registered \
email or phone number, and (for a motor / vehicle policy) the vehicle registration number,
- for x or linkedin, invites them to share these privately (e.g. via DM) rather than publicly.

Do not invent any specifics or make promises. Sign off as {company_name}. Return only the \
reply text."""


def synthesize_detail_request(entry) -> tuple[str, str]:
    """Ask the customer for identifying details when we couldn't resolve them.

    Returns ``(message, model_label)``.
    """
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set; cannot synthesize reply")
    user = "\n".join(
        [
            f"Channel: {entry.channel.value}",
            f"From: {entry.author_name or entry.author_handle}",
            "",
            "Customer message:",
            entry.content,
        ]
    )
    completion = llm.get_client().chat.completions.create(
        model=settings.openai_model,
        temperature=0.4,
        messages=[
            {
                "role": "system",
                "content": DETAIL_REQUEST_PROMPT.format(company_name=settings.company_name),
            },
            {"role": "user", "content": user},
        ],
    )
    message = (completion.choices[0].message.content or "").strip()
    if not message:
        raise RuntimeError("detail-request synthesis returned an empty message")
    return message, settings.openai_model


RCA_REPLY_PROMPT = """You are a customer-care assistant for an insurance company. We have already \
IDENTIFIED this customer in our records and investigated the complaint below internally; an owning \
team is now picking it up to resolve it. Write ONE short, empathetic, channel-appropriate PUBLIC reply that:

- acknowledges the customer's experience and apologizes sincerely for the trouble,
- reassures them that we have looked into it and our team is already working on it and will reach out \
to them directly with updates,
- since we ALREADY have their account and contact details, does NOT ask them to share contact or policy \
details to identify themselves. You may optionally invite them to share a preferred contact number or \
time to reach them if they wish, but never require it and never ask them to DM their details so we can \
"locate" them.

CRITICAL — this is a PUBLIC post, so you MUST NOT disclose any internal details: do not mention \
root causes, internal gaps, process failures, ticket numbers, claim numbers, dates, employee or \
team names, insurer names, or any specifics from our internal analysis. Do not admit legal \
liability, assign blame, or make commitments about specific timelines or outcomes. Keep it warm, brief \
and human. Sign off as {company_name}. Return only the reply text, with no preamble or quotation marks."""


def synthesize_rca_reply(entry, rca_result) -> tuple[str, str]:
    """Compose a public-safe acknowledgement for a complaint that has been analyzed (RCA).

    The internal RCA summary is given only for tone; the prompt forbids leaking any of it.
    Returns ``(message, model_label)``.
    """
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set; cannot synthesize reply")
    user = "\n".join(
        [
            f"Channel: {entry.channel.value}",
            f"From: {entry.author_name or entry.author_handle}",
            "",
            "Customer message:",
            entry.content,
            "",
            "Internal context (FOR TONE ONLY — do not reveal any of it):",
            (rca_result.case_summary or "").strip(),
        ]
    )
    completion = llm.get_client().chat.completions.create(
        model=settings.openai_model,
        temperature=0.4,
        messages=[
            {
                "role": "system",
                "content": RCA_REPLY_PROMPT.format(company_name=settings.company_name),
            },
            {"role": "user", "content": user},
        ],
    )
    message = (completion.choices[0].message.content or "").strip()
    if not message:
        raise RuntimeError("RCA-reply synthesis returned an empty message")
    return message, settings.openai_model
