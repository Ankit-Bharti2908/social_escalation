"""LLM-backed classification via the pbpartners proxy.

Sends a post to the proxy and asks for {category, sentiment} as JSON.
Returns None on any failure (no key, network error, bad response) so the
caller can fall back to the free keyword rules.

Config (from .env / environment):
    LLM_PROXY_URL   e.g. https://llm-proxy.example.com/v1/messages
    LLM_MODEL       e.g. gpt-4o-mini
    LLM_API_KEY     bearer token (required to enable the LLM path)
"""
import json
import os
import re
from pathlib import Path

import requests


def _load_env():
    """Load .env into the environment so any entrypoint (CLI/API) sees the key."""
    p = Path(__file__).resolve().parent / ".env"
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


_load_env()

CATEGORIES = {"review", "hiring", "analysis", "other"}
SENTIMENTS = {"positive", "negative", "neutral"}

_PROMPT = (
    "You classify a LinkedIn post that mentions PolicyBazaar (an Indian "
    "insurance marketplace / PB Fintech).\n"
    "Pick ONE category:\n"
    "- review: a customer/individual sharing their own experience, complaint, "
    "or praise about a policy, claim, premium, or service.\n"
    "- hiring: recruitment, job opening, or walk-in drive.\n"
    "- analysis: business/market/financial analysis, company news, or stock/"
    "valuation commentary about the company.\n"
    "- other: anything else.\n"
    "Also give sentiment: positive, negative, or neutral.\n"
    'Respond with ONLY compact JSON: {"category":"...","sentiment":"..."}\n\n'
    "POST:\n"
)


def is_enabled():
    return bool(os.environ.get("LLM_API_KEY"))


def _extract_text(data):
    """Pull the model's text out of either an Anthropic- or OpenAI-shaped reply."""
    if isinstance(data.get("content"), list):          # Anthropic /v1/messages
        return "".join(b.get("text", "") for b in data["content"] if isinstance(b, dict))
    if data.get("choices"):                            # OpenAI-style
        return data["choices"][0].get("message", {}).get("content", "")
    return ""


def classify_post(text, timeout=20):
    """Return {'category':.., 'sentiment':..} from the LLM, or None on failure."""
    key = os.environ.get("LLM_API_KEY")
    url = os.environ.get("LLM_PROXY_URL", "https://llm-proxy.example.com/v1/messages")
    model = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    if not key or not (text or "").strip():
        return None
    try:
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": model,
                "max_tokens": 100,
                "messages": [{"role": "user", "content": _PROMPT + text[:4000]}],
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        body = _extract_text(resp.json())
        m = re.search(r"\{.*\}", body, re.DOTALL)
        if not m:
            return None
        parsed = json.loads(m.group(0))
        cat = str(parsed.get("category", "")).lower().strip()
        sent = str(parsed.get("sentiment", "")).lower().strip()
        out = {}
        if cat in CATEGORIES:
            out["category"] = cat
        if sent in SENTIMENTS:
            out["sentiment"] = sent
        return out or None
    except Exception:
        return None
