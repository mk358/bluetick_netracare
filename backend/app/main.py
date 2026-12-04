"""NetraCare API. Rules are in rules.py; this file only wires requests to them."""
import datetime as dt
import secrets
import threading
from collections import Counter
from contextlib import asynccontextmanager
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlmodel import Session, col, or_, select

from . import config, rules
from .auth import SESSIONS, current_user
from .db import engine, get_session, init_db
from .loader import DataPackError, clean_mobile, load_data_pack
from .models import Appointment, Doctor, DoctorSpeciality, Patient

_book_lock = threading.Lock()  # check + insert as one step (single process)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with Session(engine) as s:
        empty = s.exec(select(Doctor)).first() is None
    if empty:
        try:
            load_data_pack()
        except DataPackError as e:
            print(f"[startup] data pack not loaded: {e}")
    yield


app = FastAPI(title="NetraCare", lifespan=lifespan)

# Let the React dev server (any localhost / 127.0.0.1 port) call the API directly.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_methods=["*"],
    allow_headers=["*"],  # Authorization + Content-Type trigger the preflight
)


@app.exception_handler(rules.RuleViolation)
async def rule_violation_handler(_, exc: rules.RuleViolation):
    return JSONResponse(status_code=exc.status, content={"detail": exc.message, "code": exc.code})


# ---------------------------------------------------------------- login (R3)
class LoginIn(BaseModel):
    role: Literal["patient", "doctor", "staff"]
    name: str = ""
    mobile: Optional[str] = None     # patients
    doctor_id: Optional[int] = None  # doctors


@app.post("/login")
def login(body: LoginIn, s: Session = Depends(get_session)):
    name = body.name.strip()
    if body.role == "patient":
        mobile = clean_mobile(body.mobile or "")
        if len(mobile) != 10 or not name:
            raise HTTPException(422, "Enter a 10-digit mobile number and your name.")
        p = s.exec(select(Patient).where(Patient.mobile == mobile)).first()
        if not p:  # a new mobile creates a new patient
            p = Patient(mobile=mobile, name=name)
            s.add(p); s.commit(); s.refresh(p)
        user = {"role": "patient", "id": p.id, "name": p.name}
    elif body.role == "doctor":
        d = s.get(Doctor, body.doctor_id) if body.doctor_id else None
        if not d:
            raise HTTPException(422, "Pick a doctor from the list.")
        user = {"role": "doctor", "id": d.id, "name": d.name}
    else:
        if not name:
            raise HTTPException(422, "Enter your name.")
        user = {"role": "staff", "id": None, "name": name}
    token = secrets.token_hex(16)
    SESSIONS[token] = user
    return {"token": token, **user}


# ------------------------------------------------------------------ doctors
@app.get("/doctors")
def doctors(_: dict = Depends(current_user), s: Session = Depends(get_session)):
    out = []
    for d in s.exec(select(Doctor).order_by(Doctor.id)):
        sps = s.exec(select(DoctorSpeciality.speciality).where(DoctorSpeciality.doctor_id == d.id)).all()
        out.append({"id": d.id, "name": d.name, "specialities": sorted(sps)})
    return out


@app.get("/doctors/public")
def doctors_public(s: Session = Depends(get_session)):
    """Names only, for the doctor login screen (no login yet)."""
    return [{"id": d.id, "name": d.name} for d in s.exec(select(Doctor).order_by(Doctor.id))]


# --------------------------------------------------------------- slots (R4)
@app.get("/slots")
def slots(doctor_id: int, date: dt.date, visit_type: Literal["new", "followup"] = "new",
          _: dict = Depends(current_user), s: Session = Depends(get_session)):
    doctor = s.get(Doctor, doctor_id)
    if not doctor:
        raise HTTPException(404, "No such doctor.")
    now = config.get_now()
    minutes = config.DURATION_MINUTES[visit_type]
    step = dt.timedelta(minutes=config.SLOT_STEP_MINUTES)
    free, reasons = [], Counter()
    for start, end in config.SESSION_HOURS.values():
        t, close = dt.datetime.combine(date, start), dt.datetime.combine(date, end)
        while t + dt.timedelta(minutes=minutes) <= close:
            try:
                rules.check_booking(s, doctor=doctor, start_at=t, visit_type=visit_type, now=now)
                free.append(t.strftime("%H:%M"))
            except rules.RuleViolation as v:
                reasons[v.message] += 1
            t += step
    message = None if free else (reasons.most_common(1)[0][0] if reasons else "No slots available.")
    return {"doctor_id": doctor_id, "date": date.isoformat(), "visit_type": visit_type,
            "duration_minutes": minutes, "slots": free, "message": message}


# ----------------------------------------------- patients (staff walk-ins)
class PatientIn(BaseModel):
    name: str
    mobile: str


@app.get("/patients")
def find_patients(q: str = "", user: dict = Depends(current_user), s: Session = Depends(get_session)):
    rules.check_staff(user)
    q = q.strip()
    stmt = select(Patient).order_by(Patient.name).limit(20)
    if q:
        stmt = stmt.where(or_(col(Patient.name).ilike(f"%{q}%"), col(Patient.mobile).contains(clean_mobile(q) or q)))
    return [{"id": p.id, "name": p.name, "mobile": p.mobile} for p in s.exec(stmt)]


@app.post("/patients")
def add_patient(body: PatientIn, user: dict = Depends(current_user), s: Session = Depends(get_session)):
    """Walk-in who isn't in the system yet. Same mobile = same patient."""
    rules.check_staff(user)
    mobile, name = clean_mobile(body.mobile), body.name.strip()
    if len(mobile) != 10 or not name:
        raise HTTPException(422, "Enter a 10-digit mobile number and the patient's name.")
    p = s.exec(select(Patient).where(Patient.mobile == mobile)).first()
    if not p:
        p = Patient(mobile=mobile, name=name)
        s.add(p); s.commit(); s.refresh(p)
    return {"id": p.id, "name": p.name, "mobile": p.mobile}


# ------------------------------------------------------ appointments (R2, R5)
class BookIn(BaseModel):
    doctor_id: int
    speciality: str
    visit_type: Literal["new", "followup"]
    start_at: dt.datetime  # e.g. 2026-11-09T09:00:00 (clinic-local time)
    patient_id: Optional[int] = None  # staff only; patients always book for themselves


def _out(a: Appointment, s: Session, user: dict) -> dict:
    d, p = s.get(Doctor, a.doctor_id), s.get(Patient, a.patient_id)
    out = {"id": a.id, "doctor_id": a.doctor_id, "doctor_name": d.name, "patient_id": a.patient_id,
           "patient_name": p.name, "speciality": a.speciality, "visit_type": a.visit_type,
           "start_at": a.start_at.isoformat(), "end_at": a.end_at.isoformat(), "status": a.status,
           "cancelled_by": a.cancelled_by}
    if user["role"] == "staff":
        out["patient_mobile"] = p.mobile
    return out


def _get_appt(s: Session, appt_id: int) -> Appointment:
    a = s.get(Appointment, appt_id)
    if not a:
        raise HTTPException(404, "No such appointment.")
    return a


@app.post("/appointments", status_code=201)
def book(body: BookIn, user: dict = Depends(current_user), s: Session = Depends(get_session)):
    if user["role"] == "patient":
        if body.patient_id not in (None, user["id"]):
            raise rules.RuleViolation("not_allowed", "Patients can only book for themselves.", 403)
        patient_id = user["id"]
    elif user["role"] == "staff":
        if body.patient_id is None or not s.get(Patient, body.patient_id):
            raise HTTPException(422, "Staff must give a valid patient_id.")
        patient_id = body.patient_id
    else:
        raise rules.RuleViolation("not_allowed", "Doctors cannot book appointments.", 403)
    doctor = s.get(Doctor, body.doctor_id)
    if not doctor:
        raise HTTPException(404, "No such doctor.")
    start = body.start_at.replace(tzinfo=None)
    with _book_lock:
        speciality = rules.check_booking(s, doctor=doctor, start_at=start, visit_type=body.visit_type,
                                         now=config.get_now(), speciality=body.speciality,
                                         patient_id=patient_id)
        a = Appointment(patient_id=patient_id, doctor_id=doctor.id, speciality=speciality,
                        visit_type=body.visit_type, start_at=start,
                        end_at=start + dt.timedelta(minutes=config.DURATION_MINUTES[body.visit_type]))
        s.add(a); s.commit(); s.refresh(a)
    return _out(a, s, user)


@app.get("/appointments")
def list_appointments(date: Optional[dt.date] = None, doctor_id: Optional[int] = None,
                      user: dict = Depends(current_user), s: Session = Depends(get_session)):
    q = select(Appointment).order_by(Appointment.start_at)
    if user["role"] == "patient":
        q = q.where(Appointment.patient_id == user["id"])      # only their own
    elif user["role"] == "doctor":
        q = q.where(Appointment.doctor_id == user["id"])       # only their own schedule
    elif doctor_id:
        q = q.where(Appointment.doctor_id == doctor_id)
    if date:
        q = q.where(Appointment.start_at >= dt.datetime.combine(date, dt.time.min),
                    Appointment.start_at < dt.datetime.combine(date + dt.timedelta(days=1), dt.time.min))
    return [_out(a, s, user) for a in s.exec(q)]


@app.post("/appointments/{appt_id}/cancel")
def cancel(appt_id: int, user: dict = Depends(current_user), s: Session = Depends(get_session)):
    a = _get_appt(s, appt_id)
    now = config.get_now()
    rules.check_cancel(user, a, now)
    a.status, a.cancelled_by, a.cancelled_at = "cancelled", user["role"], now
    s.add(a); s.commit(); s.refresh(a)
    return _out(a, s, user)


@app.post("/appointments/{appt_id}/complete")
def complete(appt_id: int, user: dict = Depends(current_user), s: Session = Depends(get_session)):
    a = _get_appt(s, appt_id)
    rules.check_complete(user, a, config.get_now())
    a.status = "completed"
    s.add(a); s.commit(); s.refresh(a)
    return _out(a, s, user)
