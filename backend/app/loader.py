"""Load the data pack CSVs into the database (R1).

Safe to run many times: doctors and patients are upserted, schedule,
specialities and holidays are replaced. Appointments are never touched.

Column names are matched case-insensitively with a few aliases, so small
differences from the data pack README won't break it. If a required column
is still missing, the error says exactly which file and column.
"""
import csv
import re
from datetime import date, datetime
from pathlib import Path

from sqlmodel import Session, delete, select

from .db import engine, init_db
from .config import DATA_PACK_DIR
from .models import (Doctor, DoctorSpeciality, Holiday, Patient, WeeklySchedule)

WEEKDAYS = {n: i for i, n in enumerate(
    ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"])}
WEEKDAYS.update({k[:3]: v for k, v in list(WEEKDAYS.items())})


class DataPackError(Exception):
    pass


def _norm(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", h.strip().lower()).strip("_")


def _read(path: Path, required: dict[str, list[str]]):
    """Yield dicts keyed by canonical names. `required` maps canonical -> aliases."""
    if not path.exists():
        raise DataPackError(f"Missing file: {path}")
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        headers = {_norm(h): h for h in (reader.fieldnames or [])}
        cols = {}
        for canon, aliases in required.items():
            hit = next((a for a in [canon, *aliases] if a in headers), None)
            if hit is None:
                raise DataPackError(
                    f"{path.name}: no column for '{canon}' "
                    f"(looked for {[canon, *aliases]}; found {list(headers)})")
            cols[canon] = headers[hit]
        for row in reader:
            if not any((v or "").strip() for v in row.values()):
                continue
            yield {c: (row[src] or "").strip() for c, src in cols.items()}


def _optional(path: Path, name: str, aliases: list[str]):
    """Return the real header for an optional column, or None."""
    with path.open(newline="", encoding="utf-8-sig") as f:
        headers = {_norm(h): h for h in (csv.DictReader(f).fieldnames or [])}
    return next((headers[a] for a in [name, *aliases] if a in headers), None)


def _weekday(v: str) -> int:
    k = v.strip().lower()
    if k in WEEKDAYS:
        return WEEKDAYS[k]
    if k.isdigit() and 0 <= int(k) <= 6:
        return int(k)
    raise DataPackError(f"Unrecognised weekday '{v}'")


def _date(v: str) -> date:
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            pass
    raise DataPackError(f"Unrecognised date '{v}'")


def clean_mobile(v: str) -> str:
    digits = re.sub(r"\D", "", v)
    return digits[-10:] if len(digits) > 10 else digits


def load_data_pack(data_dir: Path = DATA_PACK_DIR) -> dict[str, int]:
    data_dir = Path(data_dir)
    init_db()
    counts = {}
    with Session(engine) as s:
        # --- doctors + specialities -------------------------------------
        p = data_dir / "doctors.csv"
        key_alias = _optional(p, "doctor_id", ["id"])
        ref_to_doc: dict[str, Doctor] = {}
        s.exec(delete(DoctorSpeciality))
        for r in _read(p, {"name": ["doctor_name", "doctor"],
                           "specialities": ["speciality", "specialty", "specialties"]}):
            doc = s.exec(select(Doctor).where(Doctor.name == r["name"])).first()
            if not doc:
                doc = Doctor(name=r["name"])
                s.add(doc)
                s.flush()
            ref_to_doc[r["name"].lower()] = doc
            for sp in re.split(r"[;|,/]", r["specialities"]):
                if sp.strip():
                    s.merge(DoctorSpeciality(doctor_id=doc.id, speciality=sp.strip()))
        if key_alias:  # also allow schedule rows to refer to doctors by CSV id
            with p.open(newline="", encoding="utf-8-sig") as f:
                for row in csv.DictReader(f):
                    nm = (row.get("name") or row.get("Name") or row.get("doctor_name") or "").strip().lower()
                    if nm in ref_to_doc:
                        ref_to_doc[row[key_alias].strip().lower()] = ref_to_doc[nm]
        counts["doctors"] = len(set(d.id for d in ref_to_doc.values()))

        # --- weekly schedule --------------------------------------------
        s.exec(delete(WeeklySchedule))
        n = 0
        for r in _read(data_dir / "weekly_schedule.csv",
                       {"doctor": ["doctor_id", "doctor_name", "name"],
                        "weekday": ["day", "day_of_week"],
                        "session": ["slot"],
                        "status": ["type", "activity"]}):
            doc = ref_to_doc.get(r["doctor"].lower())
            if not doc:
                raise DataPackError(f"weekly_schedule.csv: unknown doctor '{r['doctor']}'")
            s.add(WeeklySchedule(doctor_id=doc.id, weekday=_weekday(r["weekday"]),
                                 session={"am": "morning", "pm": "afternoon"}.get(r["session"].lower(), r["session"].lower()), status=r["status"].upper()))
            n += 1
        counts["weekly_schedule"] = n

        # --- holidays ---------------------------------------------------
        s.exec(delete(Holiday))
        n = 0
        for r in _read(data_dir / "holidays.csv",
                       {"date": ["holiday_date"], "name": ["holiday", "description", "reason"]}):
            s.add(Holiday(date=_date(r["date"]), name=r["name"] or None))
            n += 1
        counts["holidays"] = n

        # --- patients ---------------------------------------------------
        n = 0
        for r in _read(data_dir / "patients.csv",
                       {"name": ["patient_name"], "mobile": ["phone", "mobile_number", "phone_number"]}):
            m = clean_mobile(r["mobile"])
            pat = s.exec(select(Patient).where(Patient.mobile == m)).first()
            if pat:
                pat.name = r["name"]
            else:
                s.add(Patient(mobile=m, name=r["name"]))
            n += 1
        counts["patients"] = n

        s.commit()
    return counts


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Load the NetraCare data pack")
    ap.add_argument("--data-dir", default=str(DATA_PACK_DIR))
    args = ap.parse_args()
    try:
        print("Loaded:", load_data_pack(Path(args.data_dir)))
    except DataPackError as e:
        raise SystemExit(f"Data pack error: {e}")
