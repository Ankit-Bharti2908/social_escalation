"""Source-connector integration: record→payload mapping + scrape/lookup/reply
routes. The HTTP client is stubbed (no real connector services); the scrape
test exercises the real background → graph path offline (no LLM key)."""
import pytest
from fastapi.testclient import TestClient

from app import connector, graph
from app.main import app
from app.schemas import LinkedInEntryIn, Outcome, PipelineResult, XEntryIn, normalize


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


LI_POST = {
    "id": "abc123", "platform": "linkedin", "author_name": "Asha R",
    "author_handle": "asha-r", "post_url": "https://www.linkedin.com/posts/asha-r_x/",
    "text": "PB claim still pending after two weeks.", "category": "review",
    "sentiment": "negative", "likes": 5, "comments": 2, "shares": 1,
    "attachments": [], "hashtags": "#pb", "collected_at": "2026-06-19T14:09:59+00:00",
}
TW_POST = {
    "id": "tw999", "platform": "twitter", "author_name": "Angry User",
    "author_handle": "angry_user", "post_url": "https://x.com/angry_user/status/999",
    "text": "@pb my health claim is stuck!", "likes": 120, "comments": 8, "shares": 18,
}


# ── mapping: scraped record → channel payload ─────────────────────────────────
def test_post_to_entry_linkedin_is_one_to_one():
    e = connector.post_to_entry(LI_POST)
    assert isinstance(e, LinkedInEntryIn)
    assert e.id == "abc123"
    assert e.author_handle == "asha-r"
    assert e.post_url.endswith("/asha-r_x/")
    assert (e.likes, e.comments, e.shares) == (5, 2, 1)


def test_post_to_entry_twitter_remaps_fields():
    e = connector.post_to_entry(TW_POST)
    assert isinstance(e, XEntryIn)
    assert e.handle == "angry_user"
    assert e.tweet_id == "tw999"
    assert e.tweet_url.endswith("/999")
    # collector comments→replies, shares→reposts
    assert (e.likes, e.replies, e.reposts) == (120, 8, 18)


def test_post_to_entry_falls_back_to_unknown_author():
    e = connector.post_to_entry({"platform": "twitter", "text": "hi", "author_name": "", "author_handle": ""})
    assert e.handle == "unknown"


# ── GET /api/connectors (services down → reachable False, never raises) ────────
def test_list_connectors_reports_status(client):
    r = client.get("/api/connectors")
    assert r.status_code == 200
    rows = r.json()
    assert {s["name"] for s in rows} == {"collector", "metrics", "comment"}
    assert all(s["reachable"] is False for s in rows)  # nothing running in tests


# ── scrape → background job → status (collector stubbed; graph runs offline) ───
def test_scrape_runs_the_graph_for_each_post(client, monkeypatch):
    monkeypatch.setattr(connector, "collect", lambda *a, **k: {"collected": 2, "posts": [LI_POST, TW_POST]})
    # Stub the graph (covered by test_graph.py) so this stays hermetic / LLM-free;
    # we're asserting the connector's scrape→ingest plumbing, not the graph.
    monkeypatch.setattr(
        graph, "run_pipeline",
        lambda payload: PipelineResult(outcome=Outcome.NEEDS_HUMAN, is_duplicate=False, entry=normalize(payload)),
    )

    r = client.post("/api/connectors/scrape", json={"source": "linkedin"})
    assert r.status_code == 202, r.text
    run_id = r.json()["run_id"]

    run = client.get(f"/api/connectors/scrape/{run_id}").json()
    assert run["status"] == "done"
    assert run["collected"] == 2
    assert run["ingested"] == 2
    assert len(run["outcomes"]) == 2
    assert all(o["entry_id"] and o["outcome"] for o in run["outcomes"])


def test_scrape_status_unknown_run_id_404s(client):
    assert client.get("/api/connectors/scrape/does-not-exist").status_code == 404


# ── lookup + reply proxy the (stubbed) connector client ────────────────────────
def test_lookup_returns_engagement(client, monkeypatch):
    monkeypatch.setattr(
        connector, "metrics",
        lambda post_url, platform=None: {"platform": "linkedin", "post_url": post_url, "likes": 12, "comments": 3},
    )
    r = client.get("/api/connectors/lookup", params={"post_url": "https://x/y"})
    assert r.status_code == 200
    assert (r.json()["likes"], r.json()["comments"]) == (12, 3)


def test_reply_publishes(client, monkeypatch):
    monkeypatch.setattr(
        connector, "comment",
        lambda post_url, message, platform=None: {"platform": "x", "post_url": post_url, "message": message, "status": "posted"},
    )
    r = client.post("/api/connectors/reply", json={"post_url": "https://x/y", "message": "thanks for flagging"})
    assert r.status_code == 200
    assert r.json()["status"] == "posted"


def test_lookup_service_down_returns_503(client, monkeypatch):
    def boom(post_url, platform=None):
        raise RuntimeError("connection refused")
    monkeypatch.setattr(connector, "metrics", boom)
    assert client.get("/api/connectors/lookup", params={"post_url": "https://x/y"}).status_code == 503
