"""The 13 manual checks (handout section 09) plus R2, R3, R4. 'Today' = Mon 2 Nov 2026, 10:00."""
import pytest

MON, THU, SUN, HOLIDAY = "2026-11-09", "2026-11-05", "2026-11-08", "2026-11-11"


def login(c, role, **kw):
    r = c.post("/login", json={"role": role, **kw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}, r.json()


def patient(c, name, mobile):
    return login(c, "patient", name=name, mobile=mobile)


@pytest.fixture
def ids(client):
    docs = {d["name"].split()[-1]: d["id"] for d in client.get("/doctors/public").json()}
    return docs  # {"Rao": 1, "Iyer": 2, ...}


def book(c, h, doc, when, spec="Cataract", vt="new", patient_id=None):
    body = {"doctor_id": doc, "speciality": spec, "visit_type": vt, "start_at": when}
    if patient_id:
        body["patient_id"] = patient_id
    return c.post("/appointments", json=body, headers=h)


def refused(r, code, status=409):
    assert r.status_code == status, r.text
    assert r.json()["code"] == code, r.text
    assert r.json()["detail"]


# ---------------------------------------------------------------- section 09
def test_01_book_new_consultation_20_min(client, ids):
    h, _ = patient(client, "Asha Verma", "9000000001")
    r = book(client, h, ids["Rao"], f"{MON}T09:00:00")
    assert r.status_code == 201
    assert r.json()["start_at"].endswith("09:00:00") and r.json()["end_at"].endswith("09:20:00")


def test_02_same_slot_other_patient_refused(client, ids):
    a, _ = patient(client, "Asha Verma", "9000000001")
    b, _ = patient(client, "Ravi Kumar", "9000000002")
    assert book(client, a, ids["Rao"], f"{MON}T09:00:00").status_code == 201
    refused(book(client, b, ids["Rao"], f"{MON}T09:00:00"), "slot_taken")
    refused(book(client, b, ids["Rao"], f"{MON}T09:10:00"), "slot_taken")  # overlaps the 20 min visit
    assert book(client, b, ids["Rao"], f"{MON}T09:20:00").status_code == 201  # next free mark


def test_03_rao_thursday_morning_surgery(client, ids):
    h, _ = patient(client, "Asha Verma", "9000000001")
    r = book(client, h, ids["Rao"], f"{THU}T09:00:00")
    refused(r, "doctor_in_surgery")
    assert "surgery" in r.json()["detail"]


def test_04_iyer_thursday_not_at_clinic(client, ids):
    h, _ = patient(client, "Asha Verma", "9000000001")
    for t in ("09:00", "14:00"):
        r = book(client, h, ids["Iyer"], f"{THU}T{t}:00")
        refused(r, "doctor_off")
        assert "not at the clinic on Thursdays" in r.json()["detail"]


@pytest.mark.parametrize("when", [f"{MON}T13:30:00", f"{SUN}T10:00:00", f"{HOLIDAY}T10:00:00"])
def test_05_clinic_closed(client, ids, when):
    h, _ = patient(client, "Asha Verma", "9000000001")
    refused(book(client, h, ids["Rao"], when), "clinic_closed")


def test_06_would_end_after_1pm(client, ids):
    h, _ = patient(client, "Asha Verma", "9000000001")
    refused(book(client, h, ids["Rao"], f"{MON}T12:50:00"), "ends_after_closing")


@pytest.mark.parametrize("when", ["2026-12-03T10:00:00", "2026-11-02T09:00:00", "2026-10-30T10:00:00"])
def test_07_outside_window(client, ids, when):
    h, _ = patient(client, "Asha Verma", "9000000001")
    refused(book(client, h, ids["Rao"], when), "outside_booking_window")


def test_07b_last_day_of_window_ok(client, ids):
    h, _ = patient(client, "Asha Verma", "9000000001")
    assert book(client, h, ids["Rao"], "2026-12-02T10:00:00").status_code == 201


def test_08_doctor_doesnt_cover_speciality(client, ids):
    h, _ = patient(client, "Asha Verma", "9000000001")
    refused(book(client, h, ids["Khan"], f"{MON}T10:00:00", spec="Glaucoma"), "speciality_not_covered")


def test_09_one_active_booking_per_speciality(client, ids):
    h, _ = patient(client, "Asha Verma", "9000000001")
    assert book(client, h, ids["Rao"], f"{MON}T09:00:00").status_code == 201
    refused(book(client, h, ids["Rao"], f"{MON}T11:00:00"), "one_active_per_speciality")
    refused(book(client, h, ids["Iyer"], f"{MON}T11:00:00"), "one_active_per_speciality")
    # a different speciality is fine
    assert book(client, h, ids["Rao"], f"{MON}T11:00:00", spec="Retina").status_code == 201


def test_10_followup_never_seen_or_other_doctor(client, ids):
    h, _ = patient(client, "Asha Verma", "9000000001")
    refused(book(client, h, ids["Rao"], f"{MON}T10:00:00", vt="followup"), "follow_up_not_allowed")


def test_11_late_cancel_patient_refused_staff_ok(client, ids):
    h, _ = patient(client, "Asha Verma", "9000000001")
    staff, _ = login(client, "staff", name="Priya")
    appt = book(client, h, ids["Rao"], "2026-11-02T11:00:00").json()  # starts in 1 hour
    r = client.post(f"/appointments/{appt['id']}/cancel", headers=h)
    refused(r, "late_cancel")
    assert "Please contact Staff" in r.json()["detail"]
    r = client.post(f"/appointments/{appt['id']}/cancel", headers=staff)
    assert r.status_code == 200 and r.json()["status"] == "cancelled"


def test_11b_patient_can_cancel_exactly_2_hours_before(client, ids):
    h, _ = patient(client, "Asha Verma", "9000000001")
    appt = book(client, h, ids["Rao"], "2026-11-02T12:00:00").json()
    assert client.post(f"/appointments/{appt['id']}/cancel", headers=h).status_code == 200


def test_12_cancelled_slot_is_free_again(client, ids):
    a, _ = patient(client, "Asha Verma", "9000000001")
    b, _ = patient(client, "Ravi Kumar", "9000000002")
    appt = book(client, a, ids["Rao"], f"{MON}T09:00:00").json()
    assert client.post(f"/appointments/{appt['id']}/cancel", headers=a).status_code == 200
    assert book(client, b, ids["Rao"], f"{MON}T09:00:00").status_code == 201
    # and the cancelled patient may book that speciality again
    assert book(client, a, ids["Rao"], f"{MON}T10:00:00").status_code == 201


# ---------------------------------------------------------------------- R2
def test_r2_followup_after_completed_visit(client, ids):
    a, ainfo = patient(client, "Asha Verma", "9000000001")
    rao, _ = login(client, "doctor", doctor_id=ids["Rao"])
    appt = book(client, a, ids["Rao"], f"{MON}T09:00:00").json()
    assert client.post(f"/appointments/{appt['id']}/complete", headers=rao).json()["status"] == "completed"
    refused(book(client, a, ids["Iyer"], f"{MON}T10:00:00", vt="followup"), "follow_up_not_allowed")
    r = book(client, a, ids["Rao"], f"{MON}T10:00:00", vt="followup")
    assert r.status_code == 201 and r.json()["end_at"].endswith("10:10:00")  # 10 minutes


def test_r2_only_own_doctor_can_complete(client, ids):
    a, _ = patient(client, "Asha Verma", "9000000001")
    iyer, _ = login(client, "doctor", doctor_id=ids["Iyer"])
    appt = book(client, a, ids["Rao"], f"{MON}T09:00:00").json()
    refused(client.post(f"/appointments/{appt['id']}/complete", headers=iyer), "not_your_appointment", 403)
    refused(client.post(f"/appointments/{appt['id']}/complete", headers=a), "not_allowed", 403)


# ---------------------------------------------------------------------- R3
def test_r3_patient_cannot_see_or_cancel_anothers(client, ids):
    a, _ = patient(client, "Asha Verma", "9000000001")
    b, _ = patient(client, "Ravi Kumar", "9000000002")
    appt = book(client, a, ids["Rao"], f"{MON}T09:00:00").json()
    assert client.get("/appointments", headers=b).json() == []
    assert [x["id"] for x in client.get("/appointments", headers=a).json()] == [appt["id"]]
    refused(client.post(f"/appointments/{appt['id']}/cancel", headers=b), "not_your_appointment", 403)
    assert client.get("/appointments", headers=a).json()[0]["status"] == "booked"


def test_r3_role_checks(client, ids):
    a, ainfo = patient(client, "Asha Verma", "9000000001")
    b, binfo = patient(client, "Ravi Kumar", "9000000002")
    staff, _ = login(client, "staff", name="Priya")
    rao, _ = login(client, "doctor", doctor_id=ids["Rao"])
    assert client.get("/appointments").status_code == 401
    assert client.get("/slots", params={"doctor_id": 1, "date": MON}).status_code == 401
    # patient cannot book for someone else; doctor cannot book; staff must name a patient
    refused(book(client, a, ids["Rao"], f"{MON}T09:00:00", patient_id=binfo["id"]), "not_allowed", 403)
    refused(book(client, rao, ids["Rao"], f"{MON}T09:00:00"), "not_allowed", 403)
    assert book(client, staff, ids["Rao"], f"{MON}T09:00:00").status_code == 422
    # staff walk-in booking, sees mobile; doctor sees only own schedule
    r = book(client, staff, ids["Rao"], f"{MON}T09:00:00", patient_id=binfo["id"])
    assert r.status_code == 201 and r.json()["patient_mobile"] == "9000000002"
    assert len(client.get("/appointments", headers=rao).json()) == 1
    iyer, _ = login(client, "doctor", doctor_id=ids["Iyer"])
    assert client.get("/appointments", headers=iyer).json() == []
    assert len(client.get("/appointments", headers=staff, params={"date": MON}).json()) == 1


def test_r3_new_mobile_creates_patient(client):
    _, i1 = patient(client, "Brand New", "9222222222")
    _, i2 = patient(client, "Brand New", "9222222222")
    assert i1["id"] == i2["id"]


# ---------------------------------------------------------------------- R4
def test_r4_slots(client, ids):
    h, _ = patient(client, "Asha Verma", "9000000001")
    r = client.get("/slots", params={"doctor_id": ids["Rao"], "date": THU}, headers=h).json()
    assert r["slots"][0] == "14:00" and not any(t < "13:00" for t in r["slots"])  # no Thursday morning
    iyer = client.get("/slots", params={"doctor_id": ids["Iyer"], "date": THU}, headers=h).json()
    assert iyer["slots"] == [] and "not at the clinic" in iyer["message"]
    assert client.get("/slots", params={"doctor_id": ids["Rao"], "date": SUN}, headers=h).json()["slots"] == []

    new = client.get("/slots", params={"doctor_id": ids["Rao"], "date": MON, "visit_type": "new"}, headers=h).json()
    fu = client.get("/slots", params={"doctor_id": ids["Rao"], "date": MON, "visit_type": "followup"}, headers=h).json()
    assert "12:40" in new["slots"] and "12:50" not in new["slots"]
    assert "12:50" in fu["slots"] and new["duration_minutes"] == 20 and fu["duration_minutes"] == 10

    assert "09:00" in new["slots"]
    appt = book(client, h, ids["Rao"], f"{MON}T09:00:00").json()
    after = client.get("/slots", params={"doctor_id": ids["Rao"], "date": MON}, headers=h).json()["slots"]
    assert "09:00" not in after and "09:10" not in after and "09:20" in after  # slot disappears
    client.post(f"/appointments/{appt['id']}/cancel", headers=h)
    again = client.get("/slots", params={"doctor_id": ids["Rao"], "date": MON}, headers=h).json()["slots"]
    assert "09:00" in again  # and returns on cancel


def test_every_offered_slot_is_bookable(client, ids):
    h, _ = patient(client, "Asha Verma", "9000000001")
    slots = client.get("/slots", params={"doctor_id": ids["Rao"], "date": MON}, headers=h).json()["slots"]
    assert slots and book(client, h, ids["Rao"], f"{MON}T{slots[-1]}:00").status_code == 201


def test_staff_patient_lookup_and_walkin(client, ids):
    staff, _ = login(client, "staff", name="Priya")
    a, _ = patient(client, "Asha Verma", "9000000001")
    assert client.get("/patients", params={"q": "asha"}, headers=a).status_code == 403
    assert [p["name"] for p in client.get("/patients", params={"q": "asha"}, headers=staff).json()] == ["Asha Verma"]
    assert client.get("/patients", params={"q": "9000000001"}, headers=staff).json()[0]["name"] == "Asha Verma"
    new = client.post("/patients", json={"name": "Walk In", "mobile": "98765 43210"}, headers=staff).json()
    again = client.post("/patients", json={"name": "Walk In", "mobile": "9876543210"}, headers=staff).json()
    assert new["id"] == again["id"] and new["mobile"] == "9876543210"
    assert book(client, staff, ids["Rao"], f"{MON}T09:00:00", patient_id=new["id"]).status_code == 201
