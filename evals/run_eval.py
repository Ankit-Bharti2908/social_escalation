"""Run the golden set through the REAL graph (no parallel code path) and print a scorecard.

Measures: triage workability agreement, product/issue tagging, fault correctness, routing, and
groundedness (every causal claim cites evidence that exists). Runs offline (deterministic) with
no key; uses gpt-4o-mini/gpt-4o when OPENAI_API_KEY is set.

Run:  uv run python -m evals.run_eval
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from app.config import settings
from app.service import process_mention
from app.trace.store import get_store

GOLDEN = Path(__file__).with_name("golden.jsonl")


async def run() -> list[dict]:
    settings.mcp_mode = "direct"  # reliable, no subprocess for the eval batch
    from data.gen.gen_identity import generate
    if not Path(settings.identity_db_path).exists():
        generate()
    get_store().reset()

    cases = [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line.strip()]
    results: list[dict] = []
    for r in cases:
        r["mention"].setdefault("created_at", "2026-06-13T10:00:00+00:00")
        final = await process_mention(r["mention"], f"eval-{r['id']}")
        exp = r["expected"]
        triage = final.get("triage") or {}
        verdict = final.get("verdict") or {}
        ids = {e["evidence_id"] for e in final.get("evidence", [])}
        chain = verdict.get("causal_chain", [])
        wants_fault = "fault" in exp
        grounded = (bool(chain) and all(c.get("cites") and all(x in ids for x in c["cites"]) for c in chain)) \
            if wants_fault else None
        results.append({
            "id": r["id"],
            "workable_ok": triage.get("workable") == exp.get("workable"),
            "product_ok": (not exp.get("workable")) or "product" not in exp or triage.get("product") == exp["product"],
            "issue_ok": (not exp.get("workable")) or "issue_type" not in exp or triage.get("issue_type") == exp["issue_type"],
            "fault_ok": ("fault" not in exp) or verdict.get("fault") == exp["fault"],
            "route_ok": ("route" not in exp) or final.get("route") == exp["route"],
            "grounded": grounded,
            "got": {"workable": triage.get("workable"), "product": triage.get("product"),
                    "issue": triage.get("issue_type"), "fault": verdict.get("fault"),
                    "route": final.get("route")},
        })
    return results


def scorecard(results: list[dict]) -> None:
    n = len(results)

    def rate(k: str) -> float:
        vals = [r[k] for r in results if r[k] is not None]
        return (sum(1 for v in vals if v) / len(vals)) if vals else 1.0

    print(f"\n=== Golden-set scorecard · {n} cases · real graph "
          f"({'OpenAI' if settings.has_openai else 'deterministic'}) ===")
    for key, label in [("workable_ok", "triage workable"), ("product_ok", "product"),
                       ("issue_ok", "issue_type"), ("fault_ok", "fault"),
                       ("route_ok", "route"), ("grounded", "groundedness")]:
        applicable = sum(1 for r in results if r[key] is not None)
        print(f"  {label:16s}: {rate(key) * 100:5.1f}%   ({applicable} applicable)")

    fails = [r for r in results
             if any(r[k] is False for k in ("workable_ok", "product_ok", "issue_ok", "fault_ok", "route_ok"))]
    print("  --- mismatches ---")
    if not fails:
        print("   (none)")
    for r in fails:
        bad = [k.replace("_ok", "") for k in ("workable_ok", "product_ok", "issue_ok", "fault_ok", "route_ok")
               if r[k] is False]
        print(f"   x {r['id']}: {bad} · got {r['got']}")


if __name__ == "__main__":
    scorecard(asyncio.run(run()))
