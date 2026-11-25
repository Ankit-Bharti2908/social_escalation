"""RCA agent: grounding critic + endpoints (agent LLM mocked, offline)."""
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import app.rca as rca
from app import repository
from app.config import settings
from app.main import app
from app.schemas import (
    IdentityCandidate,
    IdentityResolution,
    RcaActionItems,
    RcaEvent,
    RcaGap,
    RcaResult,
)


def _result_with_bogus() -> RcaResult:
    return RcaResult(
        issue_type="Claims Related Query",
        sub_issue_type="Help with Existing Claims",
        insurer="Aditya Birla",
        case_summary="Cashless claim repudiated for alleged non-disclosure of hypertension.",
        events=[RcaEvent(date="2026-05-27", description="Claim rejected",
                         source_refs=["email:2026-05-27T13:05", "bogus:x"])],
        identified_gaps=[
            RcaGap(category="Communication", title="Generic emails", detail="...",
                   source_refs=["email:2026-05-27T13:05"]),
            RcaGap(category="Hallucinated", title="bogus gap", detail="...",
                   source_refs=["nope:zzz"]),
        ],
        action_items=RcaActionItems(process=["Validate disclosure handling"]),
        current_standing="Escalated to IRDA",
        root_cause="Disputed non-disclosure of hypertension",
        confidence=0.8,
    )


def test_ground_drops_ungrounded_gaps_and_refs():
    res = rca._ground(_result_with_bogus(), {"email:2026-05-27T13:05"})
    titles = [g.title for g in res.identified_gaps]
    assert "Generic emails" in titles
    assert "bogus gap" not in titles  # ungrounded gap dropped
    assert res.events[0].source_refs == ["email:2026-05-27T13:05"]  # bogus ref filtered out
    assert res.sources_used == ["email:2026-05-27T13:05"]


@pytest.fixture
def _mock_rca(monkeypatch):
    monkeypatch.setattr(
        rca,
        "run_rca",
        lambda lead_id, **kw: (
            rca._ground(_result_with_bogus(), {"email:2026-05-27T13:05"}),
            settings.openai_rca_model,
        ),
    )


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_rca_endpoint(client, _mock_rca):
    r = client.post("/api/rca", json={"lead_id": 1014060140})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["lead_id"] == "1014060140"
    assert data["result"]["root_cause"]
    assert all(g["source_refs"] for g in data["result"]["identified_gaps"])  # all grounded


def test_rca_get_latest(client, _mock_rca):
    client.post("/api/rca", json={"lead_id": 909090})
    g = client.get("/api/rca/909090")
    assert g.status_code == 200
    assert g.json()["lead_id"] == "909090"


def test_entry_rca_uses_resolved_lead(client, _mock_rca):
    eid = client.post(
        "/api/entries",
        json={"channel": "email", "from_address": "u@example.com", "body": "claim rejected, need help urgently"},
    ).json()["id"]
    repository.insert_identity(
        IdentityResolution(
            id=uuid.uuid4().hex, entry_id=eid, identified=True, confidence=0.95, candidate_count=1,
            candidates=[IdentityCandidate(customer_id="C1", lead_id="1014060140", score=0.95,
                                          matched_on=["policy_no"])],
            created_at=datetime.now(timezone.utc),
        )
    )
    r = client.post(f"/api/entries/{eid}/rca")
    assert r.status_code == 200, r.text
    assert r.json()["entry_id"] == eid


def test_entry_rca_without_resolution_409(client, _mock_rca):
    eid = client.post(
        "/api/entries",
        json={"channel": "email", "from_address": "u@example.com", "body": "an entry with no identity resolution yet"},
    ).json()["id"]
    assert client.post(f"/api/entries/{eid}/rca").status_code == 409
