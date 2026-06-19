"""Load + validate the SOP corpus and build the deterministic (issue, sub_issue) -> SOP index.

SOP retrieval is an exact keyed lookup — NO RAG, BM25, or embeddings. SOPs are hand-authored
and well-structured, so retrieval reliability (the spec's dominant risk) collapses to a dict
lookup. Build fails loudly if any step is missing required machine-checkable metadata.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

SOP_DIR = Path(__file__).parent
_REQUIRED_STEP_KEYS = {"step_id", "actor", "action", "text"}
_VALID_ACTORS = {"customer", "PB-ops", "insurer", "sales", "finance"}


class SOPValidationError(ValueError):
    pass


def _validate(sop: dict, fname: str) -> None:
    for key in ("sop_id", "product", "owner", "issue_types", "sub_issue_types", "steps"):
        if key not in sop:
            raise SOPValidationError(f"{fname}: missing top-level key '{key}'")
    if not sop["steps"]:
        raise SOPValidationError(f"{fname}: no steps")
    for step in sop["steps"]:
        missing = _REQUIRED_STEP_KEYS - set(step)
        if missing:
            raise SOPValidationError(f"{fname} step {step.get('step_id')}: missing {missing}")
        if step["actor"] not in _VALID_ACTORS:
            raise SOPValidationError(
                f"{fname} step {step['step_id']}: bad actor {step['actor']!r}")
        # SLA steps must declare the two fields whose gap is checked.
        if step.get("sla_hours") is not None and not (step.get("start_field") and step.get("end_field")):
            raise SOPValidationError(
                f"{fname} step {step['step_id']}: sla_hours set but start_field/end_field missing")


@lru_cache(maxsize=1)
def load_sops() -> dict[str, dict]:
    sops: dict[str, dict] = {}
    for f in sorted(SOP_DIR.glob("health_*.yaml")):
        data = yaml.safe_load(f.read_text(encoding="utf-8"))
        _validate(data, f.name)
        if data["sop_id"] in sops:
            raise SOPValidationError(f"duplicate sop_id {data['sop_id']}")
        sops[data["sop_id"]] = data
    if not sops:
        raise SOPValidationError(f"no SOPs found in {SOP_DIR}")
    return sops


@lru_cache(maxsize=1)
def _index() -> tuple[dict[str, str], dict[str, str]]:
    """(by_sub_issue, by_issue) -> sop_id."""
    by_sub: dict[str, str] = {}
    by_issue: dict[str, str] = {}
    for sop in load_sops().values():
        for sit in sop["sub_issue_types"]:
            by_sub.setdefault(sit, sop["sop_id"])
        for it in sop["issue_types"]:
            by_issue.setdefault(it, sop["sop_id"])
    return by_sub, by_issue


def retrieve_sop(
    product: str,
    issue_type: str,
    sub_issue_type: str | None = None,
) -> dict | None:
    """Deterministic lookup: sub_issue first (most specific), then issue_type. Product-filtered.

    PoC scope is Health-only, so an unknown/empty product is treated as health rather than
    rejected (the text rarely names the product; identity later confirms it)."""
    if product and product not in ("health", "unknown", ""):
        return None
    by_sub, by_issue = _index()
    sop_id = (sub_issue_type and by_sub.get(sub_issue_type)) or by_issue.get(issue_type)
    if not sop_id:
        return None
    sop = load_sops()[sop_id]
    if sop["product"] != "health":
        return None
    return sop
