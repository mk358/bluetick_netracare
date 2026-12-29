# NetraCare backend (iteration 1: database, rules, endpoints)

## Gemini Fact of the Day setup
Copy `.env.example` to `.env`, set `GEMINI_API_KEY`, and optionally set
`GEMINI_MODEL`. The key is loaded by the backend and must not be committed.

When Gemini is unavailable or has no API quota, `GET /fact-of-the-day`
returns the fixed fallback fact and the required caveat.

Doctors can open a patient from their schedule to call
`GET /doctor/patients/{patient_id}/summary?appointment_id={appointment_id}`.
The backend verifies that the appointment belongs to the requesting doctor,
includes that appointment's reason and the patient's recorded profile/history,
and returns the summary with the full completed-visit notes. If Gemini is
unavailable, the summary is `Summary unavailable. See the notes below.`

## Run
```bash
pip install -r requirements.txt
# copy the 4 CSVs from the data pack into data_pack/
python -m app.loader            # optional: load now (also runs automatically on first start)
uvicorn app.main:app --reload   # then open http://127.0.0.1:8080/docs
```

## Check (R1)
In `/docs`: `POST /login` with `{"role":"patient","name":"Asha Verma","mobile":"9000000001"}`,
copy the token, click Authorize (or send `Authorization: Bearer <token>`), then `GET /doctors` -> 5 doctors.

## Tests
```bash
python -m pytest -q
```
Tests use stand-in CSVs in `tests/fixtures/` (NOT the real data pack).

## Patient chat (R3/R4)
Copy data pack 3 into `data-pack-03/`, configure `GEMINI_API_KEY`, then build the clinic index
from the backend directory with `python build_index.py`. Patients can call `POST /chat` with a
message (up to 500 characters) and the last six `{role, content}` conversation messages.
Conversation history is held only in the patient's browser and is not saved to the database.

The backend checks each original message for red flags before rewriting it or running retrieval.
A flagged chat message returns the fixed emergency response and creates an unseen Staff urgent
case marked `From chat`. If the red-flag check fails, the backend does not answer the message.

## Layout
- `app/models.py`  tables: doctor, doctorspeciality, weeklyschedule, holiday, patient, appointment
- `app/loader.py`  CSV loader (repeatable; never touches appointments)
- `app/rules.py`   ALL clinic rules (booking, cancel, complete) in one place
- `app/main.py`    FastAPI endpoints; they only call rules.py
- `app/auth.py`    in-memory login tokens
- `app/config.py`  session hours, durations, 30-day window, 2-hour cut-off, `get_now()`
- `data_pack/`     put the real CSVs here

## Try it in /docs (http://127.0.0.1:8080/docs)
1. `POST /login` as a patient, a doctor (`doctor_id`, see `GET /doctors/public`) and staff. Click **Authorize** and paste a token.
   Swap tokens to act as a different role.
2. `GET /slots` (doctor, date, visit_type), then `POST /appointments` with a start time from the list.
3. Doctor: `POST /appointments/{id}/complete`; then the patient can book `visit_type: "followup"` with that doctor only.
4. `POST /appointments/{id}/cancel` as patient (needs 2+ hours notice) and as staff (any time).
Refusals return `{"detail": "<plain-words message>", "code": "<rule>"}`.

To test with a fixed date: `NETRACARE_NOW=2026-11-02T10:00 uvicorn app.main:app --reload`

## Assumptions to confirm against the data pack
- Session hours (`config.SESSION_HOURS`): morning 09:00-13:00, afternoon 14:00-17:00.
- A doctor can mark a visit completed any time (`COMPLETE_ONLY_AFTER_START = False`) so it can be tried by hand.
