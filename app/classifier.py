"""First LLM agent: classify an inbound entry's content.

Outputs a single category, a confidence (0-1), and a short reason, via OpenAI structured
output. Requires ``OPENAI_API_KEY`` to be set — there is no offline fallback.

This agent is intentionally a plain callable — it knows nothing about *how* it's triggered.
Wiring it to ingest, a batch job, or an orchestration graph later is a separate concern.
"""
from __future__ import annotations

from . import llm
from .config import settings
from .schemas import ClassificationResult

SYSTEM_PROMPT = """You are a triage classifier for an insurance company's social media and \
support inbox. Read the message and assign exactly one category.

Judge the AUTHOR'S RELATIONSHIP to us, not just whether a question mark or our name appears. \
COMPLAINT, QUERY, FEEDBACK, and LEAD apply only when the author is a customer, prospect, or someone \
acting on their behalf, engaging US about OUR product or service — reporting a problem, asking us for \
help, or showing intent to buy. A message that merely names, tags, or discusses the company while being \
about something else is NOT one of these.

Categories:
- SPAM: promotional junk, scams, phishing, or mass irrelevant content.
- COMPLAINT: a customer reports a problem, grievance, delay, denial, or dissatisfaction with our \
product/service that needs resolution.
- APPRECIATION: praise or thanks for our product/service.
- NEWS: news, press, market analysis, research, or third-party reporting/commentary — including \
thought-leadership, academic, or industry posts that discuss or name the company (often alongside \
competitors) rather than asking anything of us.
- QUERY: a genuine question or help/how-to request DIRECTED AT US about our product or service (not a \
complaint). A rhetorical or discussion question the author poses to their own audience (e.g. "what do \
you all think about X?") is NOT a query to us.
- FEEDBACK: a suggestion or constructive feedback about our product/service that isn't a complaint.
- LEAD: sales intent — the author wants to buy, get a quote, or renew a policy.
- OTHER: on-topic but none of the above, including a passing brand mention with no request of us \
(e.g. a personal or career update that happens to mention us).

When the author is not actually asking us for help, reporting an issue to us, or trying to buy — even \
if they pose a question or tag us — prefer NEWS (if it reads as commentary / analysis / press) or OTHER \
over QUERY / COMPLAINT / LEAD.

Respond with the category, a confidence between 0 and 1, and a one-sentence reason."""


def _openai_classify(content: str) -> ClassificationResult:
    completion = llm.get_client().chat.completions.parse(
        model=settings.openai_model,
        temperature=0,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": content},
        ],
        response_format=ClassificationResult,
    )
    result = completion.choices[0].message.parsed
    if result is None:
        raise RuntimeError("classifier returned no structured result")
    result.confidence = max(0.0, min(1.0, result.confidence))  # clamp defensively
    return result


def classify(content: str) -> tuple[ClassificationResult, str]:
    """Classify content with the LLM. Returns ``(result, model_label)``."""
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set; cannot classify")
    return _openai_classify(content), settings.openai_model
