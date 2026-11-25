"""Tests for the surfing pipeline. Run: python3 -m pytest  (or python3 tests/test_pipeline.py)

No external deps — uses a temp DB so it never touches your real data.
"""
import os
import sys
import tempfile
from pathlib import Path

# Make project root importable when run directly.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import classify
import extract
import ingest
import store


def _patch_llm(return_value):
    """Replace the LLM classifier so tests stay offline + deterministic.
    Returns the original so the caller can restore it."""
    original = classify.classify_post
    classify.classify_post = lambda text, *a, **k: return_value
    return original


# Tests must never hit the network: disable the LLM classifier by default.
# Individual tests override via _patch_llm() as needed.
classify.classify_post = lambda *a, **k: None


def test_detects_tag():
    rec = extract.structure({"platform": "twitter", "text": "love @policybazaar service"})
    assert rec["pb_tagged"] == 1
    assert rec["pb_mention_type"] == "tag"


def test_detects_plain_mention():
    rec = extract.structure({"platform": "linkedin", "text": "Policy Bazaar has good plans"})
    assert rec["pb_mentioned"] == 1
    assert rec["pb_tagged"] == 0
    assert rec["pb_mention_type"] == "mention"


def test_ignores_competitor_post():
    rec = extract.structure({"platform": "twitter", "text": "Acko vs Digit, which is better?"})
    assert rec["pb_mentioned"] == 0
    assert rec["pb_mention_type"] == "none"


def test_classification_comes_from_llm():
    orig = _patch_llm({"category": "review", "sentiment": "negative"})
    try:
        rec = extract.structure({"text": "policybazaar claim rejected, awful"})
        assert rec["category"] == "review"
        assert rec["sentiment"] == "negative"
    finally:
        classify.classify_post = orig


def test_classification_unknown_without_llm():
    orig = _patch_llm(None)   # simulate no key / failure
    try:
        rec = extract.structure({"text": "policybazaar something"})
        assert rec["category"] == "unknown"
        assert rec["sentiment"] == "unknown"
    finally:
        classify.classify_post = orig


def test_dedup_on_save():
    orig = _patch_llm(None)
    raws = ingest.load(Path(__file__).resolve().parent.parent / "data" / "sample_posts.csv")
    records = extract.structure_many(raws)
    classify.classify_post = orig
    with tempfile.TemporaryDirectory() as d:
        db = Path(d) / "t.db"
        ins1, skip1 = store.save_posts(records, db)
        ins2, skip2 = store.save_posts(records, db)  # same data again
        assert ins1 == len(records)
        assert ins2 == 0 and skip2 == len(records)  # all duplicates second time


def _run_all():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = 0
    for fn in fns:
        fn()
        print(f"  ok  {fn.__name__}")
        passed += 1
    print(f"\n{passed}/{len(fns)} tests passed")


if __name__ == "__main__":
    _run_all()
