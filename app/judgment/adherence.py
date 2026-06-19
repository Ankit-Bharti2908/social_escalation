"""Deterministic SOP adherence check — the core grounding mechanism (IMPLEMENTATION.md §5.4).

For each SOP step that declares sla_hours + start_field + end_field, compute met / breached /
pending / not_started from the claim+policy date fields. The FIRST breached step whose actor
is PB-ops is the root cause and routing target. NO LLM — date math is what makes the output an
adjudication (fault grounded in SOP + evidence) rather than a summary.
"""
from __future__ import annotations

from datetime import datetime, timezone

_FORMATS = ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S")


def _parse(s) -> datetime | None:
    if not s:
        return None
    s = str(s)
    for fmt in _FORMATS:
        try:
            d = datetime.strptime(s, fmt)
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def check_adherence(sop: dict, facts: dict) -> dict:
    """facts = merged claim+policy dict. Returns per-step statuses + the root-cause step."""
    results: list[dict] = []
    for step in sop.get("steps", []):
        sla = step.get("sla_hours")
        sf, ef = step.get("start_field"), step.get("end_field")
        status, detail = "not_applicable", ""
        if sla is not None and sf and ef:
            start, end = _parse(facts.get(sf)), _parse(facts.get(ef))
            if start is None:
                status, detail = "not_started", f"{sf} missing"
            elif end is not None:
                hours = (end - start).total_seconds() / 3600
                if hours > sla:
                    status, detail = "breached", f"{hours:.0f}h vs SLA {sla}h"
                else:
                    status, detail = "met", f"{hours:.0f}h within {sla}h"
            else:
                overdue = (_now() - start).total_seconds() / 3600
                if overdue > sla:
                    status, detail = "breached", f"pending {overdue:.0f}h > SLA {sla}h ({ef} missing)"
                else:
                    status, detail = "pending", f"pending {overdue:.0f}h within {sla}h"
        results.append({
            "step_id": step["step_id"], "actor": step["actor"], "action": step["action"],
            "sla_hours": sla, "status": status, "detail": detail,
            "sop_id": sop.get("sop_id"), "start_field": sf, "end_field": ef,
        })

    first_breach = next((r for r in results if r["status"] == "breached"), None)
    pb_breach = next((r for r in results if r["status"] == "breached" and r["actor"] == "PB-ops"), None)
    root = pb_breach or first_breach
    return {
        "sop_id": sop.get("sop_id"), "owner": sop.get("owner"),
        "steps": results, "breached_step": root,
        "breached_actor": root["actor"] if root else None,
    }
