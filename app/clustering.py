"""Repost / duplicate detection — merge the same underlying issue across many handles
into one *trend* cluster with an originating (earliest) post.

Matching is deterministic and cheap:
  1. a shared HARD identifier (same claim / policy / ticket number) → definitely the same
     incident, regardless of wording;
  2. otherwise the normalized LLM *topic label* — exact match, or fuzzy match
     (rapidfuzz token_sort_ratio ≥ SIGNATURE_FUZZ) to absorb light rewording.

No embeddings needed: the LLM already canonicalizes wording into a topic label at intake,
so clustering is a label/identifier join rather than free-text similarity search.
"""
from __future__ import annotations

import re

from rapidfuzz import fuzz

SIGNATURE_FUZZ = 86


def signature(topic_label: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", "", (topic_label or "").lower())).strip()


def hard_ids(identifiers: list[dict] | None) -> set[str]:
    out: set[str] = set()
    for i in identifiers or []:
        if i.get("kind") in ("claim", "policy", "pb_ticket") and i.get("value"):
            out.add(f"{i['kind']}:{str(i['value']).strip().lower()}")
    return out


def match_cluster(
    sig: str,
    ids: set[str],
    clusters: list[dict],
) -> str | None:
    """Return the cluster_id this post belongs to, or None to start a new cluster.

    `clusters` rows carry `signature` and a precomputed `member_ids` set (union of
    members' hard identifiers). Identifier overlap wins; else (fuzzy) label match.
    """
    if not sig and not ids:
        return None
    # 1) shared hard identifier — strongest signal.
    for c in clusters:
        if ids and (ids & (c.get("member_ids") or set())):
            return c["cluster_id"]
    # 2) exact normalized label.
    for c in clusters:
        if sig and c.get("signature") == sig:
            return c["cluster_id"]
    # 3) fuzzy label.
    best, best_score = None, 0
    for c in clusters:
        cs = c.get("signature") or ""
        if not sig or not cs:
            continue
        score = fuzz.token_sort_ratio(sig, cs)
        if score > best_score:
            best, best_score = c["cluster_id"], score
    return best if best_score >= SIGNATURE_FUZZ else None
