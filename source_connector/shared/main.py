"""Social Media Surfing — PolicyBazaar mention tracker.

Usage:
  python3 main.py ingest <file.csv|file.json>   # structure + store posts
  python3 main.py list                          # show stored PB mentions
  python3 main.py reviews                        # customer reviews only (no hiring) + export
  python3 main.py tagged                         # only posts that @-tagged PB (+ export)
  python3 main.py stats                          # quick summary

Start by dropping collected posts into data/ and running `ingest`.
"""
import csv
import sys
from pathlib import Path

import ingest
import extract
import store

TAGGED_EXPORT = Path(__file__).resolve().parent / "data" / "tagged_mentions.csv"


def cmd_ingest(path):
    raws = ingest.load(path)
    records = extract.structure_many(raws)
    inserted, skipped = store.save_posts(records)
    pb = sum(r["pb_mentioned"] for r in records)
    print(f"Read {len(raws)} posts from {path}")
    print(f"  PolicyBazaar mentions found: {pb}")
    print(f"  Stored: {inserted} new, {skipped} duplicates skipped")


def cmd_list():
    rows = store.tagged_posts()
    if not rows:
        print("No PolicyBazaar mentions stored yet. Run: python3 main.py ingest <file>")
        return
    for r in rows:
        flag = "TAG" if r["pb_tagged"] else "MENTION"
        print(f"[{r['platform']:8}] {r['posted_at']:10} {flag:7} "
              f"{r['sentiment']:8} @{r['author_handle']}")
        print(f"    {r['text'][:90]}")
        print(f"    likes={r['likes']} comments={r['comments']} shares={r['shares']} "
              f"{r['post_url']}")


def cmd_reviews():
    rows = store.reviews_only()
    if not rows:
        print("No customer-review posts stored yet.")
        return
    print(f"=== {len(rows)} customer-review posts (hiring excluded) ===\n")
    for r in rows:
        print(f"[{r['platform']:8}] {r['sentiment']:8} {r['author_name'] or r['author_handle']}"
              f"  ({r['posted_at'] or 'time n/a'})")
        print(f"    {r['text'][:110]}")
        if r['post_url']:
            print(f"    {r['post_url']}")
    export = TAGGED_EXPORT.parent / "reviews.csv"
    cols = list(rows[0].keys())
    with export.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(f"\nExported -> {export}")


def cmd_tagged():
    rows = store.tagged_only()
    if not rows:
        print("No posts have tagged PolicyBazaar yet.")
        return
    print(f"=== {len(rows)} posts that tagged PolicyBazaar ===\n")
    for r in rows:
        print(f"[{r['platform']:8}] {r['posted_at'] or '----------':10} {r['sentiment']:8} "
              f"{r['author_name'] or r['author_handle']}")
        print(f"    {r['text'][:100]}")
        if r['post_url']:
            print(f"    {r['post_url']}")
    # Export so marketing can open it in Excel
    cols = list(rows[0].keys())
    with TAGGED_EXPORT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(f"\nExported -> {TAGGED_EXPORT}")


def cmd_stats():
    s = store.stats()
    print("=== Stored posts ===")
    print(f"  total:           {s['total'] or 0}")
    print(f"  PB mentions:     {s['mentions'] or 0}")
    print(f"  PB tags:         {s['tags'] or 0}")
    print(f"  sentiment  +/0/-: {s['positive'] or 0} / {s['neutral'] or 0} / {s['negative'] or 0}")


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    cmd = argv[1]
    if cmd == "ingest" and len(argv) == 3:
        cmd_ingest(argv[2])
    elif cmd == "list":
        cmd_list()
    elif cmd == "reviews":
        cmd_reviews()
    elif cmd == "tagged":
        cmd_tagged()
    elif cmd == "stats":
        cmd_stats()
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
