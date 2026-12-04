"""Central config. Later iterations add the fixed 'today' override here."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_URL = os.getenv("NETRACARE_DB", f"sqlite:///{BASE_DIR / 'netracare.db'}")
DATA_PACK_DIR = Path(os.getenv("NETRACARE_DATA", BASE_DIR / "data_pack"))

# ---- clinic rules (single source of truth for numbers) -------------------
from datetime import datetime, time

# ASSUMPTION: confirm against the data pack README / brief section 04.
SESSION_HOURS = {"morning": (time(9, 0), time(13, 0)),
                 "afternoon": (time(14, 0), time(17, 0))}
SLOT_STEP_MINUTES = 10
DURATION_MINUTES = {"new": 20, "followup": 10}
BOOKING_WINDOW_DAYS = 30
CANCEL_CUTOFF_HOURS = 2
# Doctors can complete a visit any time (so it can be tried by hand in /docs).
# Set True to require the appointment to have started.
COMPLETE_ONLY_AFTER_START = False


def get_now() -> datetime:
    """Clinic-local 'now'. Set NETRACARE_NOW=2026-11-02T10:00 to fix it (tests)."""
    v = os.getenv("NETRACARE_NOW")
    return datetime.fromisoformat(v) if v else datetime.now().replace(microsecond=0)
