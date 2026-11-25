"""Dedup precheck: the same event must never be stored twice."""
import pytest
from fastapi.testclient import TestClient

from app.dedup import compute_key
from app.main import app
from app.schemas import EmailEntryIn, XEntryIn, normalize


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _count(client) -> int:
    return len(client.get("/api/entries", params={"limit": 200}).json())


# --------------------------------------------------------------------------- #
# compute_key — pure function                                                  #
# --------------------------------------------------------------------------- #
def test_key_prefers_native_id():
    e = normalize(EmailEntryIn(from_address="a@b.com", body="hi", message_id="<m1>"))
    assert compute_key(e) == "email:id:<m1>"


def test_key_url_strips_query_and_fragment_and_lowercases_host():
    e = normalize(XEntryIn(handle="@u", text="hi", tweet_url="https://X.com/u/status/55?s=20#x"))
    assert compute_key(e) == "x:url:https://x.com/u/status/55"


def test_key_falls_back_to_content_hash_and_is_format_insensitive():
    e1 = normalize(EmailEntryIn(from_address="a@b.com", body="Hello World"))
    e2 = normalize(EmailEntryIn(from_address="a@b.com", body="hello   world"))
    assert compute_key(e1).startswith("email:hash:")
    assert compute_key(e1) == compute_key(e2)


# --------------------------------------------------------------------------- #
# end-to-end via the API                                                       #
# --------------------------------------------------------------------------- #
def test_duplicate_email_by_message_id(client):
    payload = {
        "channel": "email",
        "from_address": "dupe@example.com",
        "subject": "Dedup me",
        "body": "Same email twice.",
        "message_id": "<abc-123@mail>",
    }
    before = _count(client)
    r1 = client.post("/api/entries", json=payload)
    assert r1.status_code == 201
    r2 = client.post("/api/entries", json=payload)
    assert r2.status_code == 200
    assert r2.headers.get("X-Entry-Duplicate") == "true"
    assert r2.json()["id"] == r1.json()["id"]
    assert _count(client) == before + 1  # exactly one row added


def test_duplicate_x_by_tweet_id(client):
    payload = {"channel": "x", "handle": "@dupuser", "text": "stuck claim", "tweet_id": "999000111"}
    r1 = client.post("/api/entries", json=payload)
    r2 = client.post("/api/entries", json=payload)
    assert r1.status_code == 201 and r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]


def test_duplicate_linkedin_by_post_url(client):
    payload = {
        "channel": "linkedin",
        "author_name": "Dupe Person",
        "text": "again and again",
        "post_url": "https://linkedin.com/feed/update/urn:li:activity:777",
    }
    r1 = client.post("/api/entries", json=payload)
    r2 = client.post("/api/entries", json=payload)
    assert r1.status_code == 201 and r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]


def test_duplicate_email_without_id_uses_content(client):
    payload = {
        "channel": "email",
        "from_address": "noid@example.com",
        "subject": "whatever",
        "body": "no message id here, dedup by content",
    }
    r1 = client.post("/api/entries", json=payload)
    r2 = client.post("/api/entries", json=payload)
    assert r1.status_code == 201 and r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]


def test_different_content_is_not_deduped(client):
    base = {"channel": "email", "from_address": "distinct@example.com"}
    r1 = client.post("/api/entries", json={**base, "body": "first complaint"})
    r2 = client.post("/api/entries", json={**base, "body": "a totally different complaint"})
    assert r1.status_code == 201 and r2.status_code == 201
    assert r1.json()["id"] != r2.json()["id"]
