"""Join the classification-validation results with the source Excel (post text + URL)
and recompute each case_id deterministically, producing data/classification_review.json
for the Dashboard's Classification Review page. No LLM calls.
"""
from __future__ import annotations

import hashlib
import json

import openpyxl

XLSX = "Copy of Tickets_ (01 Jun TO 15 Jun)_1781690958.xlsx"
PLATFORM = {
    "Facebook": "facebook", "Instagram": "instagram", "LinkedIn": "linkedin",
    "Twitter": "twitter", "Youtube": "youtube", "Mobile App": "play_store",
    "iOS App": "app_store", "Google Business Location": "other",
    "Trustpilot": "other", "Topic": "other",
}


def case_id_for(platform: str, post_url: str) -> str:
    mid = "sp-" + hashlib.sha1((post_url or "").strip().lower().encode()).hexdigest()[:12]
    return f"{platform}-{mid}"


def main():
    val = json.load(open("data/classification_validation.json", encoding="utf-8"))
    by_ticket = {r["ticket"]: r for r in val}

    wb = openpyxl.load_workbook(XLSX, read_only=True, data_only=True)
    ws = wb["Tickets_11023"]
    it = ws.iter_rows(values_only=True)
    hdr = list(next(it))
    ix = {h: i for i, h in enumerate(hdr)}

    out = []
    for r in it:
        tid = r[ix["Ticket Id"]]
        if tid not in by_ticket:
            continue
        v = by_ticket[tid]
        content = (r[ix["Message"]] or r[ix["Description"]] or r[ix["Title"]] or "").strip()
        url = (r[ix["Link"]] or "").strip()
        platform = PLATFORM.get(r[ix["Media Type"]], "other")
        out.append({
            "case_id": case_id_for(platform, url),
            "ticket": tid,
            "platform": platform,
            "post_url": url,
            "author": (r[ix["User Name"]] or "").strip(),
            "content": content,
            "human_workable": v["human_workable"],
            "human_label": str(r[ix["Classifications"]] or ""),
            "human_sentiment": v["human_sent"],
            "ours_workable": v["ours_workable"],
            "ours_status": v["ours_status"],
            "product": v["product"],
            "issue_type": v["issue"],
            "sub_issue_type": v["sub_issue"],
            "severity": v["severity"],
            "ours_sentiment": v["ours_sent"],
            "priority": v["priority"],
            "dismissal_reason": v["dismissal"],
            "agree": v["agree"],
        })

    # keep the original sampled order (workable block then non-workable block)
    order = {r["ticket"]: i for i, r in enumerate(val)}
    out.sort(key=lambda r: order.get(r["ticket"], 1e9))
    json.dump(out, open("data/classification_review.json", "w", encoding="utf-8"),
              indent=2, ensure_ascii=False, default=str)
    print(f"Wrote data/classification_review.json with {len(out)} rows")
    agree = sum(r["agree"] for r in out)
    print(f"agree={agree}/{len(out)}  disagree={len(out)-agree}")


if __name__ == "__main__":
    main()
