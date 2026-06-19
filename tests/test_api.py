from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.graph import get_graph
from app.trace.store import get_store
from data.gen.gen_identity import generate


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "identity_db_path", str(tmp_path / "identity.db"))
    monkeypatch.setattr(settings, "trace_db_path", str(tmp_path / "trace.db"))
    monkeypatch.setattr(settings, "mcp_mode", "direct")
    monkeypatch.setattr(settings, "use_stub_llm", True)
    generate(str(tmp_path / "identity.db"), n_filler=20)
    get_store.cache_clear()
    get_graph.cache_clear()  # fresh checkpointer per test (isolated HITL state)

    from app.api.main import app
    with TestClient(app) as c:
        yield c


def _complaint(client, content, **kw):
    body = {"platform": "twitter", "content": content,
            "engagement": {"likes": 10, "comments": 2, "shares": 1, "views": 500}}
    body.update(kw)
    return client.post("/api/complaints", json=body)


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ok"] is True


def test_complaint_creates_case_and_appears_in_queue(client):
    r = _complaint(client, "@policybazaar my health claim 3021434 pending 10 days, no update!",
                   author_handle="@u1", author_name="Rahul Sharma", author_followers=4200)
    assert r.status_code == 200
    case_id = r.json()["case_id"]
    assert r.json()["cluster_id"]

    q = client.get("/api/queue").json()
    assert q["count"] >= 1
    assert any(c["case_id"] == case_id for c in q["cases"])

    s = client.get("/api/analytics/summary").json()
    assert s["total_cases"] >= 1


def test_reposts_merge_into_one_trend(client):
    a = _complaint(client, "my health claim is delayed 10 days, no update from policybazaar",
                   author_handle="@a").json()
    b = _complaint(client, "same issue! health claim delayed for days at policybazaar",
                   author_handle="@b").json()
    assert a["cluster_id"] == b["cluster_id"]

    trends = client.get("/api/trends").json()["trends"]
    trend = next(t for t in trends if t["cluster_id"] == a["cluster_id"])
    assert trend["size"] == 2


def test_engagement_snapshot_updates_virality(client):
    case_id = _complaint(client, "health claim delayed, awful service",
                         author_followers=50000).json()["case_id"]
    r = client.post(f"/api/case/{case_id}/engagement",
                    json={"likes": 5000, "comments": 800, "shares": 1500, "views": 200000})
    assert r.status_code == 200
    body = r.json()
    assert body["engagement_total"] > 0
    series = client.get(f"/api/case/{case_id}/engagement").json()
    assert len(series["snapshots"]) >= 2  # intake snapshot + this one


def test_case_detail_includes_post_and_cluster(client):
    case_id = _complaint(client, "refund not received after cancellation, disappointed").json()["case_id"]
    d = client.get(f"/api/case/{case_id}").json()
    assert d["case"]["case_id"] == case_id
    assert d["post"] is not None
    assert d["cluster"] is not None
    assert isinstance(d["events"], list) and d["events"]


def test_review_resume_flow(client):
    # A name-only app-store review with no hard identifier escalates to a human gate
    # only after identity ask; use a grievance to force the HITL review path.
    case_id = _complaint(
        client,
        "My cashless claim 3044120 wrongfully denied. Escalating to @IRDAIOfficial",
        author_name="Meena Iyer").json()["case_id"]
    rev = client.get(f"/api/review/{case_id}").json()
    if rev.get("paused"):
        res = client.post(f"/api/review/{case_id}", json={"action": "approve"})
        assert res.status_code == 200
