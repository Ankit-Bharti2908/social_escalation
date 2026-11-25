"""Ingest: load raw posts from CSV or JSON files (you collect them by hand).

Expected columns/keys (extras are ignored, missing ones default):
  platform, author_name, author_handle, post_url, posted_at, text,
  likes, comments, shares
"""
import csv
import json
from pathlib import Path


def from_csv(path):
    path = Path(path)
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def from_json(path):
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("posts", [data])
    return list(data)


def load(path):
    """Auto-detect by extension."""
    path = Path(path)
    if path.suffix.lower() == ".csv":
        return from_csv(path)
    if path.suffix.lower() == ".json":
        return from_json(path)
    raise ValueError(f"Unsupported file type: {path.suffix} (use .csv or .json)")
