from __future__ import annotations

from mcp_server import services


def test_get_claim_timeline():
    c = services.get_claim(claim_id="3021434")
    assert c["status"] == "pending"
    assert c["docs_received_date"] == "2026-06-01"
    assert c["intimation_forwarded_date"] == "2026-06-05"  # 96h after docs -> PB breach
    assert c["insurer"] == "TATA AIG"


def test_get_policy_exclusions_parsed():
    p = services.get_policy(policy_id="51574426")
    assert p["customer_id"] == "C-1001"
    assert "cosmetic surgery" in p["exclusions"]


def test_get_policy_by_application_id():
    p = services.get_policy(policy_id="51574911")  # Sanjay's not-yet-issued policy
    assert p["customer_id"] == "C-1003"
    assert p["issued_date"] is None


def test_search_tickets_and_comms():
    assert len(services.search_tickets("C-1001")) >= 2
    assert any(c["kind"] == "email" for c in services.get_comms(customer_id="C-1001"))
