# NetraCare frontend (React + Vite)

Screens for the three roles: Patient (find doctors, pick a free time, book, cancel, see own appointments),
Staff (all appointments by day/doctor, find or add a walk-in patient, book for them, cancel anything),
Doctor (own schedule by day, patient in each slot, mark completed).
Every refusal from the API is shown in plain words (e.g. "Dr. Iyer is not at the clinic on Thursdays.").

## Run (two terminals)
```bash
# 1. backend (port 8000)
cd backend && uvicorn app.main:app --reload

# 2. frontend (port 5173)
cd frontend && npm install && npm run dev
```
Open http://localhost:5173. The browser calls `/api/...` and Vite forwards it to FastAPI, so no CORS setup is needed.

## Notes
- All rules are enforced by the backend; the screens only show what the API returns.
- Dates in the picker use your computer's clock. If you started the backend with `NETRACARE_NOW=...`,
  pick dates relative to that day.
- Font: Atkinson Hyperlegible (made for low-vision readers), loaded from Google Fonts; falls back to system fonts offline.
