"""Extraction agent tests (agent mocked, so the suite stays offline)."""
import pytest
from fastapi.testclient import TestClient

import app.extractor as extractor
from app.config import settings
from app.main import app
from app.schemas import ExtractionResult, Product


def _fake_extract(content: str) -> tuple[ExtractionResult, str]:
    return (
        ExtractionResult(
            insured_name="Ravi Kumar",
            insurer_name="HDFC Ergo",
            product=Product.HEALTH,
            policy_no="P-12345",
            plan_name="Optima Secure",
            vehicle_registration_number="MH12AB1234",
        ),
        settings.openai_model,
    )


@pytest.fixture(autouse=True)
def _mock_extractor(monkeypatch):
    monkeypatch.setattr(extractor, "extract", _fake_extract)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _make_entry(client, body: str) -> str:
    r = client.post(
        "/api/entries",
        json={"channel": "email", "from_address": "u@example.com", "body": body},
    )
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def test_extract_returns_structured_fields(client):
    eid = _make_entry(client, "My health policy P-12345 with HDFC Ergo for Ravi Kumar is delayed.")
    r = client.post(f"/api/entries/{eid}/extract")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["entry_id"] == eid
    assert data["insured_name"] == "Ravi Kumar"
    assert data["insurer_name"] == "HDFC Ergo"
    assert data["product"] == "Health"
    assert data["policy_no"] == "P-12345"
    assert data["plan_name"] == "Optima Secure"
    assert data["vehicle_registration_number"] == "MH12AB1234"
    assert data["model"] == settings.openai_model


def test_get_latest_extraction(client):
    eid = _make_entry(client, "Need help with my motor policy claim status.")
    posted = client.post(f"/api/entries/{eid}/extract").json()
    got = client.get(f"/api/entries/{eid}/extraction")
    assert got.status_code == 200
    assert got.json()["id"] == posted["id"]


def test_extract_unknown_entry_404(client):
    assert client.post("/api/entries/nope/extract").status_code == 404


def test_get_extraction_before_any_404(client):
    eid = _make_entry(client, "Unrelated note 555 about nothing in particular.")
    assert client.get(f"/api/entries/{eid}/extraction").status_code == 404
