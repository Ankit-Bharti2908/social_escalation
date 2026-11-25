"""CRT Playbook SOP retrieval (Excel via openpyxl).

Loads the playbook workbook once (cached) and exposes ``retrieve_sop`` — a keyword search
over the sheets (Claims SOP, Escalation Matrix, …) returning the rows relevant to a given
issue / insurer for the LLM to check the case against. Resilient if the file is missing.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from .config import settings


@lru_cache(maxsize=1)
def _sheets() -> dict[str, list[list[str]]]:
    path = Path(settings.playbook_path)
    if not path.exists():
        return {}
    import openpyxl  # lazy: only needed when a playbook is present

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    out: dict[str, list[list[str]]] = {}
    for name in wb.sheetnames:
        rows: list[list[str]] = []
        for row in wb[name].iter_rows(values_only=True):
            cells = [str(c).strip() for c in row if c is not None and str(c).strip()]
            if cells:
                rows.append(cells)
        out[name] = rows
    wb.close()
    return out


def retrieve_sop(
    issue_type: str | None = None,
    sub_issue_type: str | None = None,
    insurer: str | None = None,
    max_rows: int = 12,
) -> dict:
    """Return playbook rows matching the issue/insurer keywords, grouped by sheet."""
    sheets = _sheets()
    if not sheets:
        return {"available": False, "sheets": [], "matched": {}}

    terms = [t.lower() for t in (insurer, issue_type, sub_issue_type) if t]
    matched: dict[str, list[list[str]]] = {}
    for name, rows in sheets.items():
        hits: list[list[str]] = []
        for cells in rows:
            text = " ".join(cells).lower()
            if not terms or any(t in text for t in terms):
                hits.append(cells)
            if len(hits) >= max_rows:
                break
        if hits:
            matched[name] = hits

    return {
        "available": True,
        "sheets": list(sheets.keys()),
        "query": {"issue_type": issue_type, "sub_issue_type": sub_issue_type, "insurer": insurer},
        "matched": matched,
    }
