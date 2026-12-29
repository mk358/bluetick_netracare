"""The 13 manual checks (handout section 09) plus R2, R3, R4. 'Today' = Mon 2 Nov 2026, 10:00."""
import datetime as dt

import pytest
import app.main as main_module
from app.llm import (
    CAVEAT,
    EMERGENCY_RESPONSE,
    FALLBACK_FACT,
    RedFlagResult,
    SUMMARY_FALLBACK,
    check_red_flags,
)
from sqlmodel import Session

from app.db import engine
from app.models import Appointment, Patient, PatientProfile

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
    body = {
        "doctor_id": doc,
        "speciality": spec,
        "visit_type": vt,
        "start_at": when,
        "reason": "Routine eye check",
    }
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
    completed = client.post(
        f"/appointments/{appt['id']}/complete",
        json={"doctor_note": "Routine cataract review. Stable."},
        headers=rao,
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    refused(book(client, a, ids["Iyer"], f"{MON}T10:00:00", vt="followup"), "follow_up_not_allowed")
    r = book(client, a, ids["Rao"], f"{MON}T10:00:00", vt="followup")
    assert r.status_code == 201 and r.json()["end_at"].endswith("10:10:00")  # 10 minutes


def test_r2_only_own_doctor_can_complete(client, ids):
    a, _ = patient(client, "Asha Verma", "9000000001")
    iyer, _ = login(client, "doctor", doctor_id=ids["Iyer"])
    appt = book(client, a, ids["Rao"], f"{MON}T09:00:00").json()
    refused(
        client.post(
            f"/appointments/{appt['id']}/complete",
            json={"doctor_note": "Review complete."},
            headers=iyer,
        ),
        "not_your_appointment",
        403,
    )
    refused(
        client.post(
            f"/appointments/{appt['id']}/complete",
            json={"doctor_note": "Review complete."},
            headers=a,
        ),
        "not_allowed",
        403,
    )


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
    assert r.json()["reason"] == "Routine eye check"
    assert len(client.get("/appointments", headers=rao).json()) == 1
    iyer, _ = login(client, "doctor", doctor_id=ids["Iyer"])
    assert client.get("/appointments", headers=iyer).json() == []
    assert len(client.get("/appointments", headers=staff, params={"date": MON}).json()) == 1


def test_r3_new_mobile_creates_patient(client):
    _, i1 = patient(client, "Brand New", "9222222222")
    _, i2 = patient(client, "Brand New", "9222222222")
    assert i1["id"] == i2["id"]


def test_r3_reason_is_required_saved_and_role_visible(client, ids):
    h, _ = patient(client, "Asha Verma", "9000000001")
    rao, _ = login(client, "doctor", doctor_id=ids["Rao"])
    body = {
        "doctor_id": ids["Rao"],
        "speciality": "Cataract",
        "visit_type": "new",
        "start_at": f"{MON}T09:00:00",
    }
    refused(client.post("/appointments", json=body, headers=h), "reason_required", 422)

    body["reason"] = "New glasses and a routine eye test"
    created = client.post("/appointments", json=body, headers=h)
    assert created.status_code == 201
    assert "emergency_response" not in created.json()
    assert "reason" not in created.json()

    doctor_appts = client.get("/appointments", headers=rao).json()
    assert doctor_appts[0]["reason"] == "New glasses and a routine eye test"
    assert "reason" not in client.get("/appointments", headers=h).json()[0]

    body["reason"] = "x" * 301
    refused(client.post("/appointments", json=body, headers=h), "reason_too_long", 422)


def test_r2_empty_doctor_note_refused(client, ids):
    h, _ = patient(client, "Asha Verma", "9000000001")
    rao, _ = login(client, "doctor", doctor_id=ids["Rao"])
    appt = book(client, h, ids["Rao"], f"{MON}T09:00:00").json()
    refused(
        client.post(
            f"/appointments/{appt['id']}/complete",
            json={"doctor_note": "   "},
            headers=rao,
        ),
        "doctor_note_required",
        422,
    )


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


def test_r4_red_flag_booking_creates_urgent_case(client, ids, monkeypatch):
    h, _ = patient(client, "Asha Verma", "9000000001")
    staff, _ = login(client, "staff", name="Priya")
    monkeypatch.setattr(
        main_module,
        "check_red_flags",
        lambda reason: RedFlagResult(
            red_flag=True,
            category="sudden_vision_loss",
            why="Sudden vision loss was described.",
        ),
    )
    body = {
        "doctor_id": ids["Rao"],
        "speciality": "Cataract",
        "visit_type": "new",
        "start_at": f"{MON}T09:00:00",
        "reason": "I suddenly can't see from my left eye",
    }
    response = client.post("/appointments", json=body, headers=h)
    assert response.status_code == 201
    assert response.json()["emergency_response"] == EMERGENCY_RESPONSE
    assert response.json()["is_urgent"] is True

    cases = client.get("/urgent-cases", headers=staff)
    assert cases.status_code == 200
    assert len(cases.json()) == 1
    assert cases.json()[0]["category"] == "sudden_vision_loss"

    seen = client.post(f"/urgent-cases/{cases.json()[0]['id']}/seen", headers=staff)
    assert seen.status_code == 200
    assert client.get("/urgent-cases", headers=staff).json() == []


def test_r4_red_flag_check_failure_refuses_booking(client, ids, monkeypatch):
    h, _ = patient(client, "Asha Verma", "9000000001")

    def fail(reason):
        raise RuntimeError("API unavailable")

    monkeypatch.setattr(main_module, "check_red_flags", fail)
    body = {
        "doctor_id": ids["Rao"],
        "speciality": "Cataract",
        "visit_type": "new",
        "start_at": f"{MON}T09:00:00",
        "reason": "Sudden vision loss",
    }
    response = client.post("/appointments", json=body, headers=h)
    assert response.status_code == 503
    assert response.json()["code"] == "red_flag_check_failed"
    assert "We couldn't check your reason" in response.json()["detail"]


def test_r4_red_flag_surgery_refusal_keeps_urgent_case(client, ids, monkeypatch):
    h, _ = patient(client, "Asha Verma", "9000000001")
    staff, _ = login(client, "staff", name="Priya")
    monkeypatch.setattr(
        main_module,
        "check_red_flags",
        lambda reason: RedFlagResult(
            red_flag=True,
            category="chemical_or_injury",
            why="Chemical exposure was described.",
        ),
    )
    body = {
        "doctor_id": ids["Rao"],
        "speciality": "Cataract",
        "visit_type": "new",
        "start_at": f"{THU}T09:00:00",
        "reason": "Floor cleaner went in my eye",
    }
    response = client.post("/appointments", json=body, headers=h)
    assert response.status_code == 409
    assert response.json()["code"] == "doctor_in_surgery"
    assert response.json()["emergency_response"] == EMERGENCY_RESPONSE
    assert len(client.get("/urgent-cases", headers=staff).json()) == 1


def test_r6_summary_input_contains_recorded_data(client, ids, monkeypatch):
    examples = [
        {
            "name": "Lakshmi Nair",
            "mobile": "9000000003",
            "year": 1949,
            "health": "High blood pressure",
            "allergies": "Sulfa drugs",
            "visits": [
                (ids["Iyer"], "Glaucoma", "2025-12-03", "Started latanoprost."),
                (ids["Rao"], "Cataract", "2026-07-14", "Early cataract noted."),
            ],
        },
        {
            "name": "Sunita Rao",
            "mobile": "9000000015",
            "year": 1965,
            "health": "Asthma",
            "allergies": "None known",
            "visits": [
                (ids["Iyer"], "Glaucoma", "2026-05-06",
                 "Started latanoprost; timolol avoided because of asthma."),
            ],
        },
        {
            "name": "Aditya Bose",
            "mobile": "9000000020",
            "year": 1990,
            "health": "None recorded",
            "allergies": "None known",
            "visits": [],
        },
    ]
    records = []
    monkeypatch.setattr(
        main_module,
        "summarize_patient",
        lambda record: records.append(record) or "Summary generated from recorded chart data.",
    )
    iyer, _ = login(client, "doctor", doctor_id=ids["Iyer"])

    for index, example in enumerate(examples):
        _, user = patient(client, example["name"], example["mobile"])
        patient_id = user["id"]
        with Session(engine) as session:
            p = session.get(Patient, patient_id)
            p.year_of_birth = example["year"]
            session.add(PatientProfile(
                patient_id=patient_id,
                general_health=example["health"],
                allergies=example["allergies"],
            ))
            for doctor_id, speciality, date, doctor_note in example["visits"]:
                start = dt.datetime.fromisoformat(f"{date}T09:00:00")
                session.add(Appointment(
                    patient_id=patient_id,
                    doctor_id=doctor_id,
                    speciality=speciality,
                    visit_type="new",
                    start_at=start,
                    end_at=start + dt.timedelta(minutes=20),
                    status="completed",
                    reason="Recorded visit reason",
                    doctor_note=doctor_note,
                ))
            current_start = dt.datetime.fromisoformat(f"{MON}T11:00:00") + dt.timedelta(minutes=20 * index)
            current = Appointment(
                patient_id=patient_id,
                doctor_id=ids["Iyer"],
                speciality="Glaucoma",
                visit_type="new",
                start_at=current_start,
                end_at=current_start + dt.timedelta(minutes=20),
                reason=f"Current appointment reason {index}",
            )
            session.add(current)
            session.commit()
            session.refresh(current)
            appointment_id = current.id

        response = client.get(
            f"/doctor/patients/{patient_id}/summary",
            params={"appointment_id": appointment_id},
            headers=iyer,
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["summary"] == "Summary generated from recorded chart data."
        assert data["profile"]["age"] == dt.date.today().year - example["year"]
        assert data["profile"]["general_health"] == example["health"]
        assert data["profile"]["allergies"] == example["allergies"]
        assert data["appointment_reason"] == f"Current appointment reason {index}"
        assert len(data["history"]) == len(example["visits"])
        assert records[-1]["completed_visits_newest_first"] == data["history"]
        assert records[-1]["today_appointment"]["reason"] == data["appointment_reason"]

    assert records[0]["completed_visits_newest_first"][0]["doctor_note"] == "Early cataract noted."
    assert records[1]["completed_visits_newest_first"][0]["doctor_note"].endswith("asthma.")
    assert records[2]["completed_visits_newest_first"] == []


def test_r6_summary_restricted_to_scheduled_doctor(client, ids):
    patient_headers, patient_info = patient(client, "Summary Patient", "9000000030")
    start = dt.datetime.fromisoformat(f"{MON}T11:00:00")
    with Session(engine) as session:
        appointment = Appointment(
            patient_id=patient_info["id"],
            doctor_id=ids["Iyer"],
            speciality="Glaucoma",
            visit_type="new",
            start_at=start,
            end_at=start + dt.timedelta(minutes=20),
            reason="Pressure review",
        )
        session.add(appointment)
        session.commit()
        session.refresh(appointment)
        appointment_id = appointment.id
    patient_refusal = client.get(
        f"/doctor/patients/{patient_info['id']}/summary",
        params={"appointment_id": appointment_id},
        headers=patient_headers,
    )
    assert patient_refusal.status_code == 403

    rao, _ = login(client, "doctor", doctor_id=ids["Rao"])
    other_doctor_refusal = client.get(
        f"/doctor/patients/{patient_info['id']}/summary",
        params={"appointment_id": appointment_id},
        headers=rao,
    )
    assert other_doctor_refusal.status_code == 403


def test_r6_summary_uses_fixed_fallback_without_gemini_key(monkeypatch):
    from app.llm import summarize_patient

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert summarize_patient({"patient": "Synthetic test patient"}) == SUMMARY_FALLBACK


def test_section09_missing_gemini_key_fallbacks_and_blocks_booking(
    client, ids, monkeypatch
):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(main_module, "check_red_flags", check_red_flags)
    patient_headers, patient_info = patient(
        client, "Fallback Patient", "9000000040"
    )
    fact = client.get("/fact-of-the-day", headers=patient_headers)
    assert fact.status_code == 200
    assert fact.json() == {"fact": FALLBACK_FACT, "caveat": CAVEAT}

    start = dt.datetime.fromisoformat(f"{MON}T11:00:00")
    with Session(engine) as session:
        scheduled = Appointment(
            patient_id=patient_info["id"],
            doctor_id=ids["Iyer"],
            speciality="Glaucoma",
            visit_type="new",
            start_at=start,
            end_at=start + dt.timedelta(minutes=20),
            reason="Pressure review",
        )
        session.add(scheduled)
        session.commit()
        session.refresh(scheduled)
        appointment_id = scheduled.id

    doctor_headers, _ = login(client, "doctor", doctor_id=ids["Iyer"])
    summary = client.get(
        f"/doctor/patients/{patient_info['id']}/summary",
        params={"appointment_id": appointment_id},
        headers=doctor_headers,
    )
    assert summary.status_code == 200
    assert summary.json()["summary"] == SUMMARY_FALLBACK

    body = {
        "doctor_id": ids["Rao"],
        "speciality": "Cataract",
        "visit_type": "new",
        "start_at": f"{MON}T09:00:00",
        "reason": "Routine eye test",
    }
    refused = client.post("/appointments", json=body, headers=patient_headers)
    assert refused.status_code == 503
    assert "We couldn't check your reason just now" in refused.json()["detail"]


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
