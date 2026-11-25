"""Identity-resolution tests against a small seeded bookings DB (no CSV, no network)."""
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import app.resolver as resolver
from app import bookings, repository
from app.main import app
from app.schemas import Entry, Extraction, Product

BOOKINGS = [
    {"booking_date": "2026-02-10", "lead_id": "L1", "customer_id": "C100",
     "insured_name": "Ravi Kumar", "product": "Health",
     "insurer": "HDFC Ergo General Insurance Co. Ltd.", "plan_name": "Optima Secure",
     "status": "Sale Complete", "policy_no": "2800000022509500000", "registration_number": ""},
    {"booking_date": "2026-02-10", "lead_id": "L2", "customer_id": "C200",
     "insured_name": "Ravi Kumar", "product": "Motor",
     "insurer": "ICICI Lombard General Insurance Co. Ltd.", "plan_name": "Comprehensive",
     "status": "Sale Complete", "policy_no": "POL-MOTOR-0001", "registration_number": "MH12AB1234"},
    {"booking_date": "2026-02-10", "lead_id": "L3", "customer_id": "C300",
     "insured_name": "Sandeep Kumar", "product": "Motor",
     "insurer": "The Oriental Insurance Co. Ltd.", "plan_name": "Third Party Only",
     "status": "Sale Complete", "policy_no": "211200/31/2026/PRTL/11158146", "registration_number": ""},
]


@pytest.fixture(scope="module", autouse=True)
def _seed_bookings():
    bookings.init_schema()
    bookings.add_bookings(BOOKINGS)
    yield


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _entry(author_name=None, content="hi") -> Entry:
    now = datetime.now(timezone.utc)
    return Entry(
        id="e1", channel="email", author_handle="x@y.com", author_name=author_name,
        content=content, received_at=now, created_at=now,
    )


def _extraction(**kw) -> Extraction:
    now = datetime.now(timezone.utc)
    base = dict(
        id="x1", entry_id="e1", insured_name=None, insurer_name=None, product=Product.OTHER,
        policy_no=None, plan_name=None, vehicle_registration_number=None, model="test",
        created_at=now,
    )
    base.update(kw)
    return Extraction(**base)


def test_resolve_by_unique_policy_no():
    # Policy number normalization must ignore the CSV's '' prefix and the '/' separators.
    ext = _extraction(policy_no="211200/31/2026/PRTL/11158146")
    res = resolver.resolve(ext, _entry())
    assert res.identified is True
    assert res.confidence >= 0.9
    assert res.candidates[0].customer_id == "C300"
    assert "policy_no" in res.candidates[0].matched_on


def test_resolve_by_unique_vehicle_reg():
    ext = _extraction(product=Product.MOTOR, vehicle_registration_number="mh12 ab 1234")
    res = resolver.resolve(ext, _entry())
    assert res.identified is True
    assert res.candidates[0].customer_id == "C200"
    assert "registration_number" in res.candidates[0].matched_on


def test_resolve_ambiguous_name_not_identified():
    ext = _extraction(insured_name="Ravi Kumar")  # two namesakes, no strong key
    res = resolver.resolve(ext, _entry())
    assert res.identified is False
    assert len(res.candidates) >= 2


def test_resolve_uses_author_name():
    ext = _extraction(product=Product.MOTOR)  # no insured name from extraction
    res = resolver.resolve(ext, _entry(author_name="Sandeep Kumar"))
    assert any(c.customer_id == "C300" for c in res.candidates)
    assert any("author_name" in c.matched_on for c in res.candidates)


def test_resolve_no_signal_returns_empty():
    res = resolver.resolve(_extraction(), _entry())  # nothing to match on
    assert res.identified is False
    assert res.candidates == []


def test_resolve_endpoint_and_get(client):
    eid = client.post(
        "/api/entries",
        json={"channel": "email", "from_address": "u@example.com", "body": "motor policy issue"},
    ).json()["id"]
    repository.insert_extraction(
        Extraction(
            id=uuid.uuid4().hex, entry_id=eid, insured_name=None, insurer_name=None,
            product=Product.MOTOR, policy_no=None, plan_name=None,
            vehicle_registration_number="MH12AB1234", model="test",
            created_at=datetime.now(timezone.utc),
        )
    )
    resp = client.post(f"/api/entries/{eid}/resolve")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["identified"] is True
    assert data["candidate_count"] >= 1
    assert data["candidates"][0]["customer_id"] == "C200"

    got = client.get(f"/api/entries/{eid}/resolution")
    assert got.status_code == 200
    assert got.json()["id"] == data["id"]


def test_resolution_before_any_404(client):
    eid = client.post(
        "/api/entries",
        json={"channel": "email", "from_address": "u@example.com", "body": "no resolution yet zzz"},
    ).json()["id"]
    assert client.get(f"/api/entries/{eid}/resolution").status_code == 404


def test_resolve_unknown_entry_404(client):
    assert client.post("/api/entries/nope/resolve").status_code == 404
