"""ALL clinic rules live here. No FastAPI imports.

check_booking()  - every booking rule, also used (without patient/speciality)
                   to decide which slots to offer, so the two can't disagree.
check_cancel()   - who may cancel, and the 2-hour cut-off.
check_complete() - who may mark a visit completed.
A broken rule raises RuleViolation(code, message[, http status]).
"""
from datetime import datetime, timedelta
from typing import Optional

from sqlmodel import Session, select

from . import config
from .models import Appointment, Doctor, DoctorSpeciality, Holiday, WeeklySchedule

OCCUPYING = ("booked", "completed")


class RuleViolation(Exception):
    def __init__(self, code: str, message: str, status: int = 409):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def _t(t) -> str:
    return datetime.combine(datetime.min, t).strftime("%I:%M %p").lstrip("0")


def _session_of(start: datetime) -> Optional[str]:
    for name, (s, e) in config.SESSION_HOURS.items():
        if s <= start.time() < e:
            return name
    return None


def check_booking(db: Session, *, doctor: Doctor, start_at: datetime, visit_type: str,
                  now: datetime, speciality: Optional[str] = None,
                  patient_id: Optional[int] = None) -> Optional[str]:
    """Raise RuleViolation if this booking is not allowed. Returns the doctor's
    canonical speciality name when one was given."""
    end_at = start_at + timedelta(minutes=config.DURATION_MINUTES[visit_type])

    if start_at.second or start_at.microsecond or start_at.minute % config.SLOT_STEP_MINUTES:
        raise RuleViolation("not_on_slot_mark", "Start times must be on 10-minute marks (e.g. 9:00, 9:10).")

    # booking window
    if start_at <= now:
        raise RuleViolation("outside_booking_window", "That time is in the past. Pick a future time.")
    if start_at.date() > now.date() + timedelta(days=config.BOOKING_WINDOW_DAYS):
        raise RuleViolation("outside_booking_window",
                            f"Appointments can only be booked up to {config.BOOKING_WINDOW_DAYS} days ahead.")

    # clinic open?
    if start_at.weekday() == 6:
        raise RuleViolation("clinic_closed", "The clinic is closed on Sundays.")
    holiday = db.get(Holiday, start_at.date())
    if holiday:
        label = f" ({holiday.name})" if holiday.name else ""
        raise RuleViolation("clinic_closed", f"The clinic is closed on {start_at:%d %b %Y}{label}.")
    session = _session_of(start_at)
    if session is None:
        hours = " and ".join(f"{_t(s)}-{_t(e)}" for s, e in config.SESSION_HOURS.values())
        raise RuleViolation("clinic_closed", f"The clinic is closed at {_t(start_at.time())}. Hours: {hours}.")
    session_end = config.SESSION_HOURS[session][1]
    if end_at.time() > session_end or end_at.date() != start_at.date():
        raise RuleViolation("ends_after_closing",
                            f"This {config.DURATION_MINUTES[visit_type]}-minute visit would end after {_t(session_end)}.")

    # doctor's weekly schedule
    day = start_at.strftime("%A")
    status = {r.session: r.status for r in db.exec(
        select(WeeklySchedule).where(WeeklySchedule.doctor_id == doctor.id,
                                     WeeklySchedule.weekday == start_at.weekday()))}
    here = status.get(session, "OFF")
    if here == "SURGERY":
        raise RuleViolation("doctor_in_surgery", f"{doctor.name} is in surgery on {day} {session}s.")
    if here != "OPD":
        if all(status.get(n, "OFF") != "OPD" and status.get(n, "OFF") != "SURGERY" for n in config.SESSION_HOURS):
            raise RuleViolation("doctor_off", f"{doctor.name} is not at the clinic on {day}s.")
        raise RuleViolation("doctor_off", f"{doctor.name} is not at the clinic on {day} {session}s.")

    # speciality + patient rules
    canonical = None
    if speciality is not None:
        covered = db.exec(select(DoctorSpeciality.speciality)
                          .where(DoctorSpeciality.doctor_id == doctor.id)).all()
        canonical = next((c for c in covered if c.lower() == speciality.strip().lower()), None)
        if canonical is None:
            raise RuleViolation("speciality_not_covered", f"{doctor.name} doesn't cover {speciality}.")
        if patient_id is not None:
            if db.exec(select(Appointment).where(
                    Appointment.patient_id == patient_id, Appointment.speciality == canonical,
                    Appointment.status == "booked")).first():
                raise RuleViolation("one_active_per_speciality",
                                    f"There is already an active {canonical} appointment. "
                                    "Only one active booking per speciality is allowed.")
            if visit_type == "followup":
                last = db.exec(select(Appointment).where(
                    Appointment.patient_id == patient_id, Appointment.speciality == canonical,
                    Appointment.status == "completed").order_by(Appointment.start_at.desc())).first()
                if last is None or last.doctor_id != doctor.id:
                    raise RuleViolation("follow_up_not_allowed",
                                        f"A {canonical} follow-up needs a completed {canonical} visit "
                                        f"with {doctor.name}; the last visit must be with the same doctor.")

    # slot free?
    if db.exec(select(Appointment).where(
            Appointment.doctor_id == doctor.id, Appointment.status.in_(OCCUPYING),
            Appointment.start_at < end_at, Appointment.end_at > start_at)).first():
        raise RuleViolation("slot_taken", "That slot is already taken. Please pick another time.")
    return canonical


def check_cancel(user: dict, appt: Appointment, now: datetime) -> None:
    if user["role"] == "doctor":
        raise RuleViolation("not_allowed", "Doctors cannot cancel appointments. Please contact Staff.", 403)
    if user["role"] == "patient" and appt.patient_id != user["id"]:
        raise RuleViolation("not_your_appointment", "That appointment is not yours.", 403)
    if appt.status != "booked":
        raise RuleViolation("not_active", f"This appointment is already {appt.status}.")
    if user["role"] == "patient" and appt.start_at - now < timedelta(hours=config.CANCEL_CUTOFF_HOURS):
        raise RuleViolation("late_cancel",
                            f"Please contact Staff. Appointments can only be cancelled online until "
                            f"{config.CANCEL_CUTOFF_HOURS} hours before they start.")


def check_complete(user: dict, appt: Appointment, now: datetime,
                   doctor_note: Optional[str] = None) -> None:
    if user["role"] != "doctor":
        raise RuleViolation("not_allowed", "Only the doctor can mark a visit as completed.", 403)
    if appt.doctor_id != user["id"]:
        raise RuleViolation("not_your_appointment", "That appointment is not on your schedule.", 403)
    if appt.status != "booked":
        raise RuleViolation("not_active", f"This appointment is already {appt.status}.")
    if doctor_note is None or not doctor_note.strip():
        raise RuleViolation("doctor_note_required", "A doctor note is required.", 422)
    if config.COMPLETE_ONLY_AFTER_START and now < appt.start_at:
        raise RuleViolation("too_early", "This visit hasn't started yet.")


def check_staff(user: dict) -> None:
    if user["role"] != "staff":
        raise RuleViolation("not_allowed", "Only Staff can look up or add patients.", 403)
