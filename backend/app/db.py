from sqlalchemy import text
from sqlmodel import Session, SQLModel, create_engine

from .config import DATABASE_URL
from . import models  # noqa: F401  (registers tables)

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})


def init_db() -> None:
    SQLModel.metadata.create_all(engine)
    with engine.begin() as conn:  # backstop against double-booking the same start
        conn.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_active_slot ON appointment (doctor_id, start_at) "
            "WHERE status IN ('booked','completed')"))


def get_session():
    with Session(engine) as session:
        yield session
