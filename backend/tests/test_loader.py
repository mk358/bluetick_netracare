from pathlib import Path

FIX = Path(__file__).parent / "fixtures"

from fastapi.testclient import TestClient
from app.main import app
from app.loader import load_data_pack


def test_loader_is_repeatable():
    first = load_data_pack(FIX)
    second = load_data_pack(FIX)
    assert first == second
    assert first["doctors"] == 5 and first["holidays"] == 2


def test_login_as_asha_and_see_all_doctors():
    with TestClient(app) as c:  # startup loads the data pack
        r = c.post("/login", json={"role": "patient", "name": "Asha Verma", "mobile": "9000000001"})
        assert r.status_code == 200
        tok = r.json()["token"]
        docs = c.get("/doctors", headers={"Authorization": f"Bearer {tok}"}).json()
        assert len(docs) == 5
        assert c.get("/doctors").status_code == 401  # backend checks, not just the screen


def test_new_mobile_creates_patient():
    with TestClient(app) as c:
        r = c.post("/login", json={"role": "patient", "name": "New Person", "mobile": "9111111111"})
        assert r.status_code == 200
        assert c.post("/login", json={"role": "patient", "name": "New Person", "mobile": "9111111111"}).json()["id"] == r.json()["id"]
