"""Classification validation: sample N workable + N non-workable tickets from the
ORM export, push each through the real /api/complaints pipeline, then compare OUR
triage (workable vs dismissed, product/issue/severity) against the human label.

Usage:  PYTHONIOENCODING=utf-8 python scripts/validate_classification.py [N_per_class]
"""
from __future__ import annotations

import json
import sys
import urllib.request
from datetime import datetime

import openpyxl

XLSX = "Copy of Tickets_ (01 Jun TO 15 Jun)_1781690958.xlsx"
BASE = "http://127.0.0.1:8000/api"

PLATFORM = {
    "Facebook": "facebook", "Instagram": "instagram", "LinkedIn": "linkedin",
    "Twitter": "twitter", "Youtube": "youtube", "Mobile App": "play_store",
    "iOS App": "app_store", "Google Business Location": "other",
    "Trustpilot": "other", "Topic": "other",
}


def parse_dt(s):
    if not s:
        return None
    if isinstance(s, datetime):
        return s.isoformat()
    for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(str(s).strip(), fmt).isoformat()
        except ValueError:
            continue
    return None


def req(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(
        BASE + path, data=data,
        headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(r, timeout=120) as resp:
        return json.loads(resp.read().decode())


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 50
    wb = openpyxl.load_workbook(XLSX, read_only=True, data_only=True)
    ws = wb["Tickets_11023"]
    it = ws.iter_rows(values_only=True)
    hdr = list(next(it))
    ix = {h: i for i, h in enumerate(hdr)}

    work, nonwork = [], []
    for r in it:
        content = (r[ix["Message"]] or r[ix["Description"]] or r[ix["Title"]] or "").strip()
        if not content:
            continue
        cls = str(r[ix["Classifications"]] or "")
        human_workable = "Non Workable" not in cls and cls.strip() != ""
        rec = {
            "post_url": (r[ix["Link"]] or "").strip(),
            "platform": PLATFORM.get(r[ix["Media Type"]], "other"),
            "author_handle": (r[ix["Screen name"]] or r[ix["User Name"]] or "").strip() or None,
            "author_name": (r[ix["User Name"]] or "").strip() or None,
            "content": content,
            "engagement": {"likes": 0, "comments": 0, "shares": 0, "views": 0},
            "posted_at": parse_dt(r[ix["Ticket Created Time"]]),
            "lang": (r[ix["Language"]] or "en").strip()[:2].lower() or "en",
            "_human_workable": human_workable,
            "_human_cls": cls.replace("Workable", "W").replace("Non W", "NW")[:48],
            "_human_sent": r[ix["Sentiment"]],
            "_ticket": r[ix["Ticket Id"]],
        }
        if not rec["post_url"]:
            continue
        (work if human_workable else nonwork).append(rec)
        if len(work) >= n and len(nonwork) >= n:
            break

    sample = work[:n] + nonwork[:n]
    print(f"Sampled {len(work[:n])} workable + {len(nonwork[:n])} non-workable = {len(sample)}")
    print("-" * 100)

    results = []
    for i, rec in enumerate(sample, 1):
        payload = {k: v for k, v in rec.items() if not k.startswith("_")}
        try:
            res = req("POST", "/complaints", payload)
            cid = res["case_id"]
            case = req("GET", f"/case/{cid}")["case"]
            ours_workable = bool(case.get("workable"))
            row = {
                "ticket": rec["_ticket"], "platform": payload["platform"],
                "human_workable": rec["_human_workable"], "human_cls": rec["_human_cls"],
                "human_sent": rec["_human_sent"],
                "ours_workable": ours_workable, "ours_status": case.get("status"),
                "product": case.get("product"), "issue": case.get("issue_type"),
                "sub_issue": case.get("sub_issue_type"), "severity": case.get("severity"),
                "ours_sent": case.get("sentiment"), "priority": case.get("priority"),
                "dismissal": case.get("dismissal_reason"),
                "agree": rec["_human_workable"] == ours_workable,
            }
            results.append(row)
            flag = "OK " if row["agree"] else "DIFF"
            print(f"[{i:3}/{len(sample)}] {flag} H={'W ' if rec['_human_workable'] else 'NW'} "
                  f"O={'W ' if ours_workable else 'NW'} {payload['platform']:<9} "
                  f"{(case.get('issue_type') or '-'):<13} sev{case.get('severity')} "
                  f"prio={case.get('priority')} :: {rec['content'][:54]!r}")
        except Exception as e:  # noqa: BLE001
            print(f"[{i:3}/{len(sample)}] ERROR ticket {rec['_ticket']}: {e}")

    # ── Confusion matrix + agreement ──
    tp = sum(r["human_workable"] and r["ours_workable"] for r in results)
    fn = sum(r["human_workable"] and not r["ours_workable"] for r in results)
    fp = sum(not r["human_workable"] and r["ours_workable"] for r in results)
    tn = sum(not r["human_workable"] and not r["ours_workable"] for r in results)
    tot = len(results) or 1
    print("\n" + "=" * 60)
    print("CLASSIFICATION vs HUMAN ORM LABEL  (workable / non-workable)")
    print("=" * 60)
    print(f"                       OURS:Workable   OURS:Dismissed")
    print(f"  HUMAN:Workable           {tp:>5}           {fn:>5}")
    print(f"  HUMAN:NonWorkable        {fp:>5}           {tn:>5}")
    agree = tp + tn
    print(f"\nAgreement: {agree}/{tot} = {100*agree/tot:.1f}%")
    if tp + fp:
        print(f"Precision (our-workable that human agrees): {100*tp/(tp+fp):.1f}%")
    if tp + fn:
        print(f"Recall (human-workable we caught):          {100*tp/(tp+fn):.1f}%")
    print(f"\nFalse-negatives (human said workable, we dismissed): {fn}")
    print(f"False-positives (human said non-workable, we kept):  {fp}")

    # our issue mix on the ones we kept
    from collections import Counter
    iss = Counter(r["issue"] for r in results if r["ours_workable"])
    print("\nOUR issue_type on cases we kept:")
    for k, v in iss.most_common():
        print(f"  {k}: {v}")

    with open("data/classification_validation.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, default=str)
    print("\nDetail written to data/classification_validation.json")


if __name__ == "__main__":
    main()
