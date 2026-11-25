"""Deduplication-key derivation for inbound entries.

The same real-world event must never be stored twice. A *dedup key* is derived from the
strongest identifier an entry carries:

1. a channel-native id (email Message-ID, tweet id)   -> ``"<channel>:id:<id>"``
2. else the post permalink (linkedin / x url)          -> ``"<channel>:url:<norm-url>"``
3. else a fingerprint of author + normalized content   -> ``"<channel>:hash:<sha256>"``

The key is stored under a UNIQUE index, so duplicates are rejected by the database
(race-safe) and the original row is returned instead of inserting a new one.
"""
from __future__ import annotations

import hashlib
from urllib.parse import urlsplit, urlunsplit

from .schemas import Entry


def _norm_text(text: str) -> str:
    """Collapse whitespace and lowercase, so trivial formatting diffs still match."""
    return " ".join(text.split()).lower()


def _norm_url(url: str) -> str:
    """Lowercase scheme/host, drop query + fragment (tracking noise), trim trailing '/'."""
    parts = urlsplit(url.strip())
    return urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), "", "")
    )


def _hash(*parts: str) -> str:
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def compute_key(entry: Entry) -> str:
    """Derive the dedup key for an already-normalized :class:`Entry`."""
    channel = entry.channel.value
    if entry.external_id:
        return f"{channel}:id:{entry.external_id.strip()}"
    if entry.url:
        return f"{channel}:url:{_norm_url(entry.url)}"
    return f"{channel}:hash:{_hash(channel, _norm_text(entry.author_handle), _norm_text(entry.content))}"
