from sqlalchemy import text
from sqlmodel import Session, SQLModel, create_engine

from .config import DATABASE_URL
from . import models  # noqa: F401  (registers tables)

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})


def init_db() -> None:
    SQLModel.metadata.create_all(engine)
    with engine.begin() as conn:  # backstop against double-booking the same start
        def columns(table: str) -> set[str]:
            return {row[1] for row in conn.execute(text(f"PRAGMA table_info({table})"))}

        appointment_columns = columns("appointment")
        if "reason" not in appointment_columns:
            conn.execute(text("ALTER TABLE appointment ADD COLUMN reason VARCHAR NOT NULL DEFAULT ''"))
        if "doctor_note" not in appointment_columns:
            conn.execute(text("ALTER TABLE appointment ADD COLUMN doctor_note VARCHAR"))
        if "is_urgent" not in appointment_columns:
            conn.execute(text("ALTER TABLE appointment ADD COLUMN is_urgent BOOLEAN NOT NULL DEFAULT 0"))
        patient_columns = columns("patient")
        if "year_of_birth" not in patient_columns:
            conn.execute(text("ALTER TABLE patient ADD COLUMN year_of_birth INTEGER"))
        urgent_case_columns = columns("urgentcase")
        if "source" not in urgent_case_columns:
            conn.execute(text(
                "ALTER TABLE urgentcase ADD COLUMN source VARCHAR NOT NULL DEFAULT 'appointment'"
            ))
        conn.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_active_slot ON appointment (doctor_id, start_at) "
            "WHERE status IN ('booked','completed')"))


def get_session():
    with Session(engine) as session:
        yield session
