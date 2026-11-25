"""Auto-reply agent tests.

The real agent calls OpenAI, so tests replace it with a local fake (no network). The fake
echoes the name and intent so the endpoint/storage wiring can be asserted.
"""
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import app.responder as responder
from app import repository
from app.config import settings
from app.main import app
from app.schemas import Category, Classification, ReplyContext


def _fake_reply(context: ReplyContext) -> tuple[str, str]:
    name = context.author_name or "there"
    intent = context.category.value.lower() if context.category else "message"
    return f"Hi {name}, thanks for reaching out about your {intent}. We're on it.", settings.openai_model


@pytest.fixture(autouse=True)
def _mock_responder(monkeypatch):
    # Tests must never call the real OpenAI API.
    monkeypatch.setattr(responder, "synthesize_reply", _fake_reply)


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


def test_reply_generates_message(client):
    eid = _make_entry(client, "My claim has been pending for days and I'm upset.")
    r = client.post(f"/api/entries/{eid}/reply")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["entry_id"] == eid
    assert data["message"]
    assert data["model"] == settings.openai_model
    assert data["category"] is None  # not classified yet


def test_reply_uses_classification_category(client):
    eid = _make_entry(client, "Refund still not received, very disappointed in the service.")
    repository.insert_classification(
        Classification(
            id=uuid.uuid4().hex,
            entry_id=eid,
            classification=Category.COMPLAINT,
            confidence=0.9,
            reason="seeded for test",
            model="test",
            created_at=datetime.now(timezone.utc),
        )
    )
    data = client.post(f"/api/entries/{eid}/reply").json()
    assert data["category"] == "COMPLAINT"
    assert "complaint" in data["message"].lower()  # fake echoes the intent


def test_get_latest_reply(client):
    eid = _make_entry(client, "Thanks so much for the quick help earlier today!")
    posted = client.post(f"/api/entries/{eid}/reply").json()
    got = client.get(f"/api/entries/{eid}/reply")
    assert got.status_code == 200
    assert got.json()["id"] == posted["id"]


def test_reply_unknown_entry_404(client):
    assert client.post("/api/entries/nope/reply").status_code == 404


def test_get_reply_before_any_404(client):
    eid = _make_entry(client, "Some unrelated note abc987 with no follow-up.")
    assert client.get(f"/api/entries/{eid}/reply").status_code == 404
