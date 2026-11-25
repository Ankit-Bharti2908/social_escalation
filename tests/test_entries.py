"""Smoke tests for entry intake across all channels."""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_ingest_email_with_multiple_recipients(client):
    r = client.post(
        "/api/entries",
        json={
            "channel": "email",
            "from_address": "user@example.com",
            "to_addresses": ["support@insurer.com", "grievance@insurer.com"],
            "cc": ["regulator@example.org"],
            "subject": "Claim delayed",
            "body": "My health claim has been pending for 10 days.",
        },
    )
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["channel"] == "email"
    assert data["author_handle"] == "user@example.com"
    assert data["subject"] == "Claim delayed"
    assert data["content"].startswith("My health claim")
    assert data["metadata"]["to_addresses"] == [
        "support@insurer.com",
        "grievance@insurer.com",
    ]
    assert data["metadata"]["cc"] == ["regulator@example.org"]
    assert data["id"]

    # round-trips through GET /{id}
    got = client.get(f"/api/entries/{data['id']}")
    assert got.status_code == 200
    assert got.json()["id"] == data["id"]


def test_ingest_linkedin_with_engagement(client):
    # `platform` is the collector's key for the channel tag (so is `channel`).
    r = client.post(
        "/api/entries",
        json={
            "platform": "linkedin",
            "author_name": "Rahul Sharma",
            "text": "Terrible service from this insurer.",
            "post_url": "https://linkedin.com/feed/update/123",
            "likes": 42,
            "comments": 7,
            "shares": 3,
        },
    )
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["channel"] == "linkedin"
    assert data["author_handle"] == "Rahul Sharma"
    assert data["url"].endswith("/123")
    assert data["metadata"]["engagement"] == {"likes": 42, "comments": 7, "shares": 3}


def test_ingest_linkedin_collector_payload(client):
    # The exact shape emitted by the collector.
    payload = {
        "id": "71e1b161ed3d33d2",
        "platform": "linkedin",
        "author_name": "Iram Shama",
        "author_handle": "iram-shama-1b4580156",
        "author_url": "https://www.linkedin.com/in/iram-shama-1b4580156/",
        "followers": None,
        "post_url": "https://www.linkedin.com/posts/iram-shama-1b4580156_x-7473719428128382976-vDKr/",
        "posted_at": "1h",
        "text": "Thankful lines for Ragini yadav — cashless approval was quick and stress-free.",
        "pb_mention_type": "mention",
        "pb_tagged": 0,
        "pb_mentioned": 1,
        "category": "review",
        "sentiment": "positive",
        "likes": 1,
        "comments": 0,
        "shares": 0,
        "attachments": [],
        "hashtags": "",
        "collected_at": "2026-06-19T14:09:59+00:00",
    }
    r = client.post("/api/entries", json=payload)
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["channel"] == "linkedin"
    assert data["author_handle"] == "iram-shama-1b4580156"
    assert data["external_id"] == "71e1b161ed3d33d2"
    assert data["content"].startswith("Thankful lines")
    md = data["metadata"]
    assert md["author_url"].endswith("/iram-shama-1b4580156/")
    assert md["followers"] is None
    assert md["posted_at"] == "1h"
    assert md["pb_mentioned"] == 1
    assert md["category"] == "review"
    assert md["sentiment"] == "positive"
    assert md["engagement"] == {"likes": 1, "comments": 0, "shares": 0}


def test_ingest_x_keeps_engagement_in_metadata(client):
    r = client.post(
        "/api/entries",
        json={
            "channel": "x",
            "handle": "@angry_user",
            "text": "@insurer my claim is stuck!",
            "followers": 4200,
            "likes": 120,
            "reposts": 18,
        },
    )
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["channel"] == "x"
    assert data["author_handle"] == "@angry_user"
    assert data["metadata"]["followers"] == 4200
    assert data["metadata"]["engagement"]["likes"] == 120


def test_unknown_channel_is_rejected(client):
    r = client.post("/api/entries", json={"channel": "carrier_pigeon", "text": "hi"})
    assert r.status_code == 422


def test_list_and_filter(client):
    all_entries = client.get("/api/entries").json()
    channels = {e["channel"] for e in all_entries}
    assert {"email", "linkedin", "x"} <= channels

    only_x = client.get("/api/entries", params={"channel": "x"}).json()
    assert only_x and all(e["channel"] == "x" for e in only_x)
