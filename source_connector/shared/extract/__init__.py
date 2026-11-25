"""Extraction: turn a raw post into a structured record.

Category and sentiment come from the LLM classifier (see classify.py) — no
keyword/regex classification. Brand-mention/hashtag detection is still a simple
string match (it's extraction, not judgement).
"""
import hashlib
import re
from datetime import datetime, timezone

import classify

# Ways PolicyBazaar shows up in the wild.
PB_TAG_PATTERNS = [
    r"@policybazaar\b",
    r"@policy_bazaar\b",
    r"#policybazaar\b",
]
PB_NAME_PATTERNS = [
    r"\bpolicy\s*bazaar\b",   # "policybazaar" or "policy bazaar"
    r"\bpolicybazaar\.com\b",
    r"\bpb\s*fintech\b",
]

def _stable_id(platform, post_url, text):
    basis = (post_url or "") + "|" + (platform or "") + "|" + (text or "")[:200]
    return hashlib.sha1(basis.encode("utf-8")).hexdigest()[:16]


def _detect_mention(text):
    low = (text or "").lower()
    tagged = any(re.search(p, low) for p in PB_TAG_PATTERNS)
    named = any(re.search(p, low) for p in PB_NAME_PATTERNS)
    mentioned = tagged or named
    if tagged:
        mtype = "tag"
    elif named:
        mtype = "mention"
    else:
        mtype = "none"
    return mtype, tagged, mentioned


def _hashtags(text):
    return ",".join(re.findall(r"#(\w+)", text or ""))


def _to_int(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return 0


def structure(raw):
    """Map one raw post dict -> one structured record dict."""
    text = raw.get("text", "")
    platform = (raw.get("platform") or "").strip().lower()
    post_url = raw.get("post_url") or raw.get("url") or ""
    mtype, tagged, mentioned = _detect_mention(text)
    attachments = raw.get("attachments") or []
    if isinstance(attachments, str):
        attachments = [attachments] if attachments else []

    # Classification is LLM-only (no regex/keyword rules). If the LLM is
    # unavailable or fails, category/sentiment are marked "unknown".
    llm = classify.classify_post(text) or {}
    category = llm.get("category", "unknown")
    sentiment = llm.get("sentiment", "unknown")
    return {
        "id": _stable_id(platform, post_url, text),
        "platform": platform,
        "author_name": raw.get("author_name") or raw.get("author") or "",
        "author_handle": raw.get("author_handle") or raw.get("handle") or "",
        "author_url": raw.get("author_url") or "",
        "followers": raw.get("followers"),
        "post_url": post_url,
        "posted_at": raw.get("posted_at") or raw.get("date") or "",
        "text": text,
        "pb_mention_type": mtype,
        "pb_tagged": int(tagged),
        "pb_mentioned": int(mentioned),
        "category": category,
        "sentiment": sentiment,
        "likes": _to_int(raw.get("likes")),
        "comments": _to_int(raw.get("comments")),
        "shares": _to_int(raw.get("shares") or raw.get("retweets")),
        "attachments": attachments,
        "hashtags": _hashtags(text),
        "collected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def structure_many(raws):
    return [structure(r) for r in raws]
