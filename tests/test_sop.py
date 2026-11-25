"""CRT Playbook SOP retrieval (built against a tiny temp workbook, not the real 731 KB file)."""
import openpyxl

from app import sop
from app.config import settings


def test_retrieve_sop_matches_insurer(tmp_path, monkeypatch):
    path = tmp_path / "playbook.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Claims SOP"
    ws.append(["Service Category", "Insurer", "Process Steps", "TAT"])
    ws.append(["Cashless", "Star Health", "Intimate then forward to insurer", "6h"])
    ws.append(["Reimbursement", "Care", "Submit the digital claim form", "7d"])
    wb.save(path)

    monkeypatch.setattr(settings, "playbook_path", str(path))
    sop._sheets.cache_clear()
    try:
        out = sop.retrieve_sop(issue_type="cashless", sub_issue_type="", insurer="Star Health")
        assert out["available"] is True
        rows = [" ".join(r) for sheet in out["matched"].values() for r in sheet]
        assert any("Star Health" in r for r in rows)
        assert not any("Care" in r for r in rows)  # filtered to the matching insurer
    finally:
        sop._sheets.cache_clear()


def test_retrieve_sop_missing_file(monkeypatch):
    monkeypatch.setattr(settings, "playbook_path", "definitely_not_here.xlsx")
    sop._sheets.cache_clear()
    try:
        assert sop.retrieve_sop(insurer="X")["available"] is False
    finally:
        sop._sheets.cache_clear()
