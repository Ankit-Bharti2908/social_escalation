from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest

from app.config import settings
from app.schemas import CanonicalMention
from app.spine.triage import run_triage, stage0_filter


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    # Force the deterministic heuristic so triage tests don't hit the network.
    monkeypatch.setattr(settings, "use_stub_llm", True)


def _m(text: str, **kw) -> CanonicalMention:
    base = dict(mention_id="x", source="twitter", text=text,
                created_at=datetime.now(timezone.utc))
    base.update(kw)
    return CanonicalMention(**base)


def test_stage0_drops_marketing_placeholder():
    m = _m("Get a 5 Lac health plan @Rs. 373/Month https://t.co/x", is_placeholder=True)
    assert stage0_filter(m) is not None


def test_stage0_drops_emoji_only():
    assert stage0_filter(_m("🙂🙂🔥")) == "no_textual_content"


def test_stage0_keeps_genuine_complaint():
    assert stage0_filter(_m("my claim 3021434 pending 10 days no update", sentiment="negative")) is None


def test_heuristic_workable_claim_delay():
    m = _m("my health claim 3021434 has been pending 10 days, no update", sentiment="negative",
           extracted_identifiers=[{"kind": "claim", "value": "3021434", "confidence": 0.7}])
    r = asyncio.run(run_triage(m))
    assert r.workable is True
    assert r.product.value == "health"
    assert r.issue_type.value == "claim_delay"
    assert 1 <= r.severity <= 5


def test_heuristic_regulator_maxes_severity():
    m = _m("claim denied, approaching IRDAI ombudsman", sentiment="negative",
           extracted_identifiers=[{"kind": "regulator", "value": "irdai", "confidence": 0.9}])
    r = asyncio.run(run_triage(m))
    assert r.workable is True
    assert r.severity == 5


def test_heuristic_appreciation_not_workable():
    m = _m("Thank you team, great service, claim settled fast", sentiment="positive", star_rating=5)
    r = asyncio.run(run_triage(m))
    assert r.workable is False
