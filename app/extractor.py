"""Third LLM agent: extract structured insurance details from an entry's text.

Used for COMPLAINT / QUERY / OTHER entries. Pulls out the insured person, insurer, product,
policy number, and plan name. LLM-only — requires OPENAI_API_KEY. Like the other agents it's
a plain callable and doesn't care how it's triggered.
"""
from __future__ import annotations

from . import llm
from .config import settings
from .schemas import ExtractionResult

SYSTEM_PROMPT = """You extract structured insurance details from a customer's message \
(a complaint, query, or other inbound text for an insurance company). Return these fields:

- insured_name: the name of the insured person (the person the policy covers).
- insurer_name: the insurance company / insurer.
- product: one of Health, Motor, TwoWheeler, Other.
- policy_no: the policy number.
- plan_name: the insurer's plan / product name.
- vehicle_registration_number: the vehicle's registration number (for Motor / TwoWheeler), if present.

Use null for any field the message does not clearly state — do NOT guess or fabricate values.
If the product isn't clearly one of Health, Motor, or TwoWheeler, use Other."""


def extract(content: str) -> tuple[ExtractionResult, str]:
    """Extract structured details from content. Returns ``(result, model_label)``."""
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set; cannot extract")
    completion = llm.get_client().chat.completions.parse(
        model=settings.openai_model,
        temperature=0,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": content},
        ],
        response_format=ExtractionResult,
    )
    result = completion.choices[0].message.parsed
    if result is None:
        raise RuntimeError("extractor returned no structured result")
    return result, settings.openai_model
