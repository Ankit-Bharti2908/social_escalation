"""Test setup: throwaway SQLite files + offline agents, before the app is imported."""
import os
import tempfile
from pathlib import Path

_repo = Path(__file__).resolve().parent.parent
_tmp = Path(tempfile.gettempdir())

_db = _tmp / "escalation_v2_test.db"
for _p in (_db, Path(f"{_db}-wal"), Path(f"{_db}-shm")):
    try:
        _p.unlink()
    except FileNotFoundError:
        pass

_bookings = _tmp / "escalation_v2_bookings_test.db"
try:
    _bookings.unlink()
except FileNotFoundError:
    pass

os.environ["DB_PATH"] = str(_db)
os.environ["BOOKINGS_DB_PATH"] = str(_bookings)
os.environ["OPENAI_API_KEY"] = ""  # agent tests mock the LLM; never call out
os.environ["RCA_DATA_MODE"] = "fixtures"
os.environ["RCA_FIXTURES_DIR"] = str(_repo / "data" / "rca_fixtures")
os.environ["PLAYBOOK_PATH"] = str(_tmp / "no_playbook_test.xlsx")  # absent → SOP unavailable
