"""Case-action additions: reply post-state + one-click posting, the RCA draft reply,
and manual identity resolution → RCA. Agents and the connector client are stubbed so
the suite stays offline (no LLM, no real connector services)."""
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import app.classifier as classifier
import app.connector as connector
import app.extractor as extractor
import app.rca as rca
import app.resolver as resolver
import app.responder as responder
from app import bookings, repository
from app.config import settings
from app.main import app
from app.schemas import (
    Category,
    ClassificationResult,
    ExtractionResult,
    IdentityCandidate,
    IdentityResolutionResult,
    Product,
    RcaResult,
    Reply,
)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module", autouse=True)
def _seed_bookings():
    bookings.init_schema()
    bookings.add_bookings([
        {"booking_date": "2026-03-01", "lead_id": "LEADMANUAL1", "customer_id": "CMAN1",
         "insured_name": "Manual Tester", "product": "Health", "insurer": "ACME",
         "plan_name": "Plan X", "status": "Sale Complete", "policy_no": "MANUALPOL777",
         "registration_number": ""},
    ])
    yield


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _email_entry(client, body: str) -> str:
    r = client.post("/api/entries", json={"channel": "email", "from_address": "u@example.com", "body": body})
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def _linkedin_entry(client, slug: str) -> str:
    r = client.post("/api/entries", json={
        "platform": "linkedin", "author_name": "Asha R", "author_handle": "asha-r",
        "post_url": f"https://www.linkedin.com/posts/{slug}/", "text": f"PB claim pending {slug}",
    })
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def _seed_reply(entry_id: str, message: str = "Thanks for flagging — we're on it.") -> Reply:
    return repository.insert_reply(Reply(
        id=uuid.uuid4().hex, entry_id=entry_id, message=message,
        category=None, model="test", created_at=_now(),
    ))


# ── reply post-state round-trips (migration columns) ──────────────────────────
def test_reply_defaults_to_unposted(client):
    eid = _email_entry(client, "unposted reply default body")
    r = _seed_reply(eid)
    got = repository.get_reply(r.id)
    assert got is not None
    assert got.posted is False
    assert got.post_status is None and got.posted_at is None


def test_mark_reply_posted_and_edit(client):
    eid = _email_entry(client, "edit + post-state body")
    r = _seed_reply(eid, "original text")
    repository.update_reply_message(r.id, "edited text")
    repository.mark_reply_posted(r.id, "posted", _now())
    got = repository.get_reply(r.id)
    assert got.message == "edited text"
    assert got.posted is True
    assert got.post_status == "posted"
    assert got.posted_at is not None


# ── POST /reply/draft ─────────────────────────────────────────────────────────
def test_reply_draft_saves_edit(client):
    eid = _email_entry(client, "draft save body")
    _seed_reply(eid, "v1")
    r = client.post(f"/api/entries/{eid}/reply/draft", json={"message": "v2 edited"})
    assert r.status_code == 200, r.text
    assert r.json()["message"] == "v2 edited"
    assert client.get(f"/api/entries/{eid}/reply").json()["message"] == "v2 edited"


def test_reply_draft_without_reply_404(client):
    eid = _email_entry(client, "no reply draft body")
    assert client.post(f"/api/entries/{eid}/reply/draft", json={"message": "x"}).status_code == 404


# ── POST /reply/post ──────────────────────────────────────────────────────────
def test_post_reply_publishes_and_marks_posted(client, monkeypatch):
    eid = _linkedin_entry(client, "post-success")
    _seed_reply(eid, "draft to post")
    sent: dict = {}

    def fake_comment(post_url, message, platform=None):
        sent.update(post_url=post_url, message=message, platform=platform)
        return {"platform": platform, "post_url": post_url, "message": message, "status": "posted"}

    monkeypatch.setattr(connector, "comment", fake_comment)

    r = client.post(f"/api/entries/{eid}/reply/post", json={"message": "edited before posting"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["posted"] is True
    assert body["post_status"] == "posted"
    assert body["message"] == "edited before posting"
    assert sent["message"] == "edited before posting"
    assert sent["platform"] == "linkedin"


def test_post_reply_email_channel_400(client, monkeypatch):
    eid = _email_entry(client, "email not postable body")
    _seed_reply(eid)
    monkeypatch.setattr(connector, "comment", lambda *a, **k: {"status": "posted"})
    assert client.post(f"/api/entries/{eid}/reply/post", json={}).status_code == 400


def test_post_reply_no_reply_404(client):
    eid = _linkedin_entry(client, "no-reply")
    assert client.post(f"/api/entries/{eid}/reply/post", json={}).status_code == 404


def test_post_reply_connector_down_503(client, monkeypatch):
    eid = _linkedin_entry(client, "connector-down")
    _seed_reply(eid)

    def boom(*a, **k):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(connector, "comment", boom)
    assert client.post(f"/api/entries/{eid}/reply/post", json={}).status_code == 503


# ── RCA path composes a public draft reply (not posted) ───────────────────────
@pytest.fixture
def _rca_agents(monkeypatch):
    monkeypatch.setattr(classifier, "classify",
        lambda content: (ClassificationResult(classification=Category.COMPLAINT, confidence=0.9, reason="t"), settings.openai_model))
    monkeypatch.setattr(extractor, "extract",
        lambda content: (ExtractionResult(insured_name=None, insurer_name=None, product=Product.HEALTH,
                                           policy_no=None, plan_name=None, vehicle_registration_number=None), settings.openai_model))
    monkeypatch.setattr(resolver, "resolve",
        lambda extraction, entry: IdentityResolutionResult(identified=True, confidence=0.95,
            candidates=[IdentityCandidate(lead_id="1014060140", product="Health", score=0.95, matched_on=["policy_no"])]))
    monkeypatch.setattr(rca, "run_rca",
        lambda lead_id, **kw: (RcaResult(case_summary="s", root_cause="c", confidence=0.7), settings.openai_rca_model))
    monkeypatch.setattr(responder, "synthesize_rca_reply",
        lambda entry, rca_result: ("We're sorry — we've escalated this. Please DM us.", settings.openai_model))


def test_rca_pipeline_composes_draft_reply(client, _rca_agents):
    r = client.post("/api/pipeline", json={"channel": "email", "from_address": "c@example.com", "body": "rca draft reply complaint body"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["outcome"] == "rca_complete"
    assert data["rca"] is not None
    assert data["reply"] is not None
    assert "escalated" in data["reply"]["message"].lower()
    assert data["reply"]["posted"] is False


# ── POST /resolve/manual (pick candidate or enter details → RCA) ──────────────
@pytest.fixture
def _manual_agents(monkeypatch):
    monkeypatch.setattr(rca, "run_rca",
        lambda lead_id, **kw: (RcaResult(case_summary="s", root_cause="c", confidence=0.6), settings.openai_rca_model))
    monkeypatch.setattr(responder, "synthesize_rca_reply",
        lambda entry, rca_result: ("Apologies — we've escalated this.", settings.openai_model))


def test_resolve_manual_by_policy_runs_rca(client, _manual_agents):
    eid = _email_entry(client, "manual resolve by policy body")
    r = client.post(f"/api/entries/{eid}/resolve/manual", json={"policy_no": "MANUALPOL777"})
    assert r.status_code == 200, r.text
    detail = r.json()
    assert detail["resolution"]["identified"] is True
    assert detail["resolution"]["candidates"][0]["lead_id"] == "LEADMANUAL1"
    assert detail["rca"] is not None
    assert detail["reply"] is not None  # public draft composed


def test_resolve_manual_by_lead_id_runs_rca(client, _manual_agents):
    eid = _email_entry(client, "manual resolve by lead body")
    r = client.post(f"/api/entries/{eid}/resolve/manual", json={"lead_id": "DIRECTLEAD9"})
    assert r.status_code == 200, r.text
    detail = r.json()
    assert detail["rca"] is not None
    assert detail["rca"]["lead_id"] == "DIRECTLEAD9"


def test_resolve_manual_flips_run_outcome(client, monkeypatch):
    # A pipeline run that ends needs_human (so a run row exists), then a human resolves it.
    monkeypatch.setattr(classifier, "classify",
        lambda content: (ClassificationResult(classification=Category.COMPLAINT, confidence=0.9, reason="t"), settings.openai_model))
    monkeypatch.setattr(extractor, "extract",
        lambda content: (ExtractionResult(insured_name=None, insurer_name=None, product=Product.HEALTH,
                                           policy_no=None, plan_name=None, vehicle_registration_number=None), settings.openai_model))
    monkeypatch.setattr(resolver, "resolve",
        lambda extraction, entry: IdentityResolutionResult(identified=False, confidence=0.5, candidates=[
            IdentityCandidate(lead_id="CAND1", insured_name="A", product="Health", score=0.5, matched_on=["insured_name"]),
            IdentityCandidate(lead_id="CAND2", insured_name="B", product="Health", score=0.45, matched_on=["insured_name"]),
        ]))
    run = client.post("/api/pipeline", json={"channel": "email", "from_address": "h@example.com", "body": "needs human flip body"}).json()
    assert run["outcome"] == "needs_human"
    eid = run["entry"]["id"]

    monkeypatch.setattr(rca, "run_rca",
        lambda lead_id, **kw: (RcaResult(case_summary="s", root_cause="c", confidence=0.6), settings.openai_rca_model))
    monkeypatch.setattr(responder, "synthesize_rca_reply",
        lambda entry, rca_result: ("Escalated.", settings.openai_model))
    detail = client.post(f"/api/entries/{eid}/resolve/manual", json={"lead_id": "CAND1"}).json()
    assert detail["resolution"]["identified"] is True
    assert detail["rca"]["lead_id"] == "CAND1"
    assert detail["trace"]["outcome"] == "rca_complete"  # the latest run's outcome was updated


def test_resolve_manual_empty_body_400(client):
    eid = _email_entry(client, "manual resolve empty body")
    assert client.post(f"/api/entries/{eid}/resolve/manual", json={}).status_code == 400


def test_resolve_manual_unresolvable_409(client, _manual_agents):
    eid = _email_entry(client, "manual resolve unresolvable body")
    r = client.post(f"/api/entries/{eid}/resolve/manual", json={"policy_no": "NOSUCHPOLICY000"})
    assert r.status_code == 409, r.text


def test_resolve_manual_unknown_entry_404(client):
    assert client.post("/api/entries/nope/resolve/manual", json={"lead_id": "x"}).status_code == 404
