"""Background data sources for the RCA agent.

Six read-only PolicyBazaar lookups. ``settings.rca_data_mode`` selects:
- ``"fixtures"`` (default, offline): read sample JSON from ``rca_fixtures_dir``;
- ``"live"``: httpx calls to the real APIs with configured auth headers.

A missing fixture returns ``{}`` so the agent degrades gracefully.
"""
from __future__ import annotations

import json
from pathlib import Path

import httpx

from .config import settings


def _live() -> bool:
    return settings.rca_data_mode == "live"


def _fixture(name: str, key) -> dict:
    path = Path(settings.rca_fixtures_dir) / f"{name}_{key}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def _post(url: str, headers: dict, payload: dict) -> dict:
    r = httpx.post(url, headers=headers, json=payload, timeout=settings.rca_http_timeout)
    r.raise_for_status()
    return r.json()


def _get(url: str, headers: dict) -> dict:
    r = httpx.get(url, headers=headers, timeout=settings.rca_http_timeout)
    r.raise_for_status()
    return r.json()


def get_lead_summary(lead_id) -> dict:
    if not _live():
        return _fixture("lead_summary", lead_id)
    return _post(
        settings.aisummary_url,
        {"X-API-Key": settings.aisummary_api_key, "Content-Type": "application/json"},
        {"lead_id": int(lead_id), "level": "lead", "company": "PB"},
    )


def _casesummary(url: str, name: str, lead_id) -> dict:
    if not _live():
        return _fixture(name, lead_id)
    return _post(
        url,
        {"x-access-token": settings.casesummary_token, "Content-Type": "application/json"},
        {"lead_id": int(lead_id)},
    )


def get_email_summary(lead_id) -> dict:
    return _casesummary(settings.casesummary_email_url, "email_summary", lead_id)


def get_chat_summary(lead_id) -> dict:
    return _casesummary(settings.casesummary_chat_url, "chat_summary", lead_id)


def get_insurer_comments(lead_id) -> dict:
    return _casesummary(settings.casesummary_insurer_url, "insurer_comments", lead_id)


def get_open_tickets(lead_id) -> dict:
    if not _live():
        return _fixture("open_tickets", lead_id)
    return _get(
        f"{settings.ticket_list_url}/{lead_id}/5",
        {"App": settings.ticket_app, "Token": settings.ticket_token, "Content-Type": "application/json"},
    )


def get_ticket_logs(ticket_id) -> dict:
    if not _live():
        return _fixture("ticket_logs", ticket_id)
    return _get(
        f"{settings.ticket_log_url}/{ticket_id}/0",
        {"App": settings.ticket_app, "Token": settings.ticket_token},
    )
