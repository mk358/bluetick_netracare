"""Database tables (R1). Appointments is created empty; the app fills it."""
import datetime as dt
from typing import Optional

from pydantic import NaiveDatetime

from sqlmodel import Field, SQLModel, UniqueConstraint


class Doctor(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(unique=True, index=True)


class DoctorSpeciality(SQLModel, table=True):
    """One row per (doctor, speciality). A doctor may cover several."""
    doctor_id: int = Field(foreign_key="doctor.id", primary_key=True)
    speciality: str = Field(primary_key=True)


class WeeklySchedule(SQLModel, table=True):
    """What a doctor does in a session on a weekday: OPD, SURGERY or OFF."""
    __table_args__ = (UniqueConstraint("doctor_id", "weekday", "session"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    doctor_id: int = Field(foreign_key="doctor.id", index=True)
    weekday: int  # 0 = Monday ... 6 = Sunday
    session: str  # "morning" | "afternoon" (as named in the CSV, lower-cased)
    status: str   # "OPD" | "SURGERY" | "OFF"


class Holiday(SQLModel, table=True):
    date: dt.date = Field(primary_key=True)
    name: Optional[str] = None


class Patient(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    mobile: str = Field(unique=True, index=True)  # digits only
    name: str


class Appointment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    patient_id: int = Field(foreign_key="patient.id", index=True)
    doctor_id: int = Field(foreign_key="doctor.id", index=True)
    speciality: str
    visit_type: str                     # "new" | "followup"
    start_at: NaiveDatetime                  # clinic-local time
    end_at: NaiveDatetime
    status: str = "booked"              # "booked" | "cancelled" | "completed"
    created_at: NaiveDatetime = Field(default_factory=dt.datetime.now)
    cancelled_by: Optional[str] = None  # "patient" | "staff"
    cancelled_at: Optional[NaiveDatetime] = None
