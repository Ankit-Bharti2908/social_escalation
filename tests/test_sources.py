"""RCA data sources in fixtures mode (offline)."""
from app import sources


def test_open_tickets_fixture():
    data = sources.get_open_tickets("887514729")
    assert data["Data"][0]["SubIssueName"] == "Baby Addition"


def test_lead_summary_fixture():
    data = sources.get_lead_summary("887514729")
    assert len(data["response"]) >= 1


def test_email_summary_fixture():
    data = sources.get_email_summary("1014060140")
    assert data["email_summary_history"]


def test_ticket_logs_fixture_has_rca():
    data = sources.get_ticket_logs("35729118")
    fields = {e.get("FieldName") for e in data["Data"]}
    assert "RCA" in fields


def test_missing_fixture_returns_empty():
    assert sources.get_chat_summary("000000") == {}
