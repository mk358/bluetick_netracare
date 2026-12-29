import os, tempfile
from pathlib import Path

# Must run before the app is imported: throwaway DB + stand-in CSVs
os.environ["NETRACARE_DB"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["NETRACARE_DATA"] = str(Path(__file__).parent / "fixtures")

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete

from app import config
from app.auth import SESSIONS
from app.db import engine
from app.main import app
from app.models import Appointment, UrgentCase
from app.llm import RedFlagResult
import app.main as main_module

# Same fixed "today" the stretch tests use: Monday 2 Nov 2026, 10:00
NOW = "2026-11-02T10:00:00"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("NETRACARE_NOW", NOW)
    monkeypatch.setattr(
        main_module,
        "check_red_flags",
        lambda reason: RedFlagResult(red_flag=False, category=None, why="Routine visit."),
    )
    SESSIONS.clear()
    with TestClient(app) as c:
        with Session(engine) as s:
            s.exec(delete(Appointment)); s.commit()
            s.exec(delete(UrgentCase)); s.commit()
        yield c
