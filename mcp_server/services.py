"""Data-access layer behind the RCA tools + SOP lookup. READ-ONLY (capability isolation —
nothing here can mutate or post; §9.3).

These signatures ARE the tool contract. The production swap replaces the SQLite reads with
HTTP adapters of identical signatures; nothing upstream changes. The MCP server exposes
these as MCP tools; the in-process gateway can also call them directly (tests / fallback).
"""
from __future__ import annotations

import json
import sqlite3

from app.config import settings
from sop.loader import retrieve_sop as _retrieve_sop


def _conn() -> sqlite3.Connection:
    # Read-only URI mode enforces that the RCA tools cannot write to the systems of record.
    conn = sqlite3.connect(f"file:{settings.identity_db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _row(r) -> dict:
    return dict(r) if r else {}


def get_policy(policy_id: str | None = None, customer_id: str | None = None) -> dict:
    conn = _conn()
    try:
        if policy_id:
            r = conn.execute(
                "SELECT * FROM policies WHERE policy_id=? OR application_id=? OR application_id=?",
                (policy_id, policy_id, f"APP-{policy_id}")).fetchone()
        elif customer_id:
            r = conn.execute(
                "SELECT * FROM policies WHERE customer_id=? ORDER BY start_date DESC",
                (customer_id,)).fetchone()
        else:
            r = None
        d = _row(r)
        if d.get("exclusions_json"):
            try:
                d["exclusions"] = json.loads(d["exclusions_json"])
            except (TypeError, ValueError):
                d["exclusions"] = []
        return d
    finally:
        conn.close()


def get_claim(claim_id: str | None = None, policy_id: str | None = None,
              customer_id: str | None = None) -> dict:
    conn = _conn()
    try:
        if claim_id:
            r = conn.execute("SELECT * FROM claims WHERE claim_id=?", (claim_id,)).fetchone()
        elif policy_id:
            r = conn.execute(
                "SELECT * FROM claims WHERE policy_id=? ORDER BY intimation_date DESC",
                (policy_id,)).fetchone()
        elif customer_id:
            r = conn.execute(
                "SELECT * FROM claims WHERE customer_id=? ORDER BY intimation_date DESC",
                (customer_id,)).fetchone()
        else:
            r = None
        return _row(r)
    finally:
        conn.close()


def search_tickets(customer_id: str) -> list[dict]:
    conn = _conn()
    try:
        rows = conn.execute(
            "SELECT * FROM tickets WHERE customer_id=? ORDER BY created_at DESC",
            (customer_id,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_comms(customer_id: str | None = None, case_ref: str | None = None) -> list[dict]:
    conn = _conn()
    try:
        if case_ref:
            rows = conn.execute(
                "SELECT * FROM comms WHERE case_ref=? ORDER BY ts", (case_ref,)).fetchall()
        elif customer_id:
            rows = conn.execute(
                "SELECT * FROM comms WHERE customer_id=? ORDER BY ts", (customer_id,)).fetchall()
        else:
            rows = []
        return [dict(r) for r in rows]
    finally:
        conn.close()


def retrieve_sop(product: str, issue_type: str, sub_issue_type: str | None = None) -> dict | None:
    return _retrieve_sop(product, issue_type, sub_issue_type)
