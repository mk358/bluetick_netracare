import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import SearchDebug from "./SearchDebug.jsx";
import { toDateStr } from "./format.js";
import BookingForm from "./BookingForm.jsx";
import AppointmentsTable from "./AppointmentsTable.jsx";

function PatientPicker({ patient, onPick }) {
  const [q, setQ] = useState("");
  const [found, setFound] = useState([]);
  const [fresh, setFresh] = useState({ name: "", mobile: "" });
  const [error, setError] = useState("");

  useEffect(() => {
    const t = setTimeout(() => api("/patients", { params: { q } }).then(setFound).catch((e) => setError(e.message)), 200);
    return () => clearTimeout(t);
  }, [q]);

  async function addWalkIn(e) {
    e.preventDefault(); setError("");
    try { onPick(await api("/patients", { method: "POST", body: fresh })); setFresh({ name: "", mobile: "" }); }
    catch (err) { setError(err.message); }
  }

  return (
    <section className="panel" aria-label="Choose patient">
      <h2>Patient</h2>
      {patient && <p className="ok">Booking for <strong>{patient.name}</strong> ({patient.mobile}). <button className="link" onClick={() => onPick(null)}>Change</button></p>}
      {!patient && (<>
        <label>Find by name or mobile
          <input
            value={q}
            onChange={(event) => setQ(event.target.value)}
            placeholder="Asha or 9000000001"
          />
        </label>
        <ul className="plain pick">
          {found.map((p) => <li key={p.id}><button className="link" onClick={() => onPick(p)}>{p.name}</button> <span className="muted">{p.mobile}</span></li>)}
          {found.length === 0 && <li className="muted">No match. Add a walk-in below.</li>}
        </ul>
        <form onSubmit={addWalkIn} className="grid">
          <label>Walk-in name<input value={fresh.name} onChange={(event) => setFresh({ ...fresh, name: event.target.value })} required /></label>
          <label>Mobile<input type="tel" value={fresh.mobile} onChange={(event) => setFresh({ ...fresh, mobile: event.target.value })} required /></label>
          <button type="submit">Add walk-in</button>
        </form>
        {error && <p className="refusal" role="alert">{error}</p>}
      </>)}
    </section>
  );
}

export default function StaffView() {
  const [doctors, setDoctors] = useState([]);
  const [rows, setRows] = useState([]);
  const [date, setDate] = useState(toDateStr(new Date()));
  const [doctorId, setDoctorId] = useState("");
  const [allDays, setAllDays] = useState(false);
  const [patient, setPatient] = useState(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [urgent, setUrgent] = useState([]);

  const refresh = useCallback(() =>
    api("/appointments", { params: { date: allDays ? "" : date, doctor_id: doctorId } })
      .then(setRows).catch((e) => setError(e.message)), [date, doctorId, allDays]);
  useEffect(() => { api("/doctors").then(setDoctors).catch((e) => setError(e.message)); }, []);
  const refreshUrgent = useCallback(() =>
    api("/urgent-cases").then(setUrgent).catch((e) => setError(e.message)), []);
  useEffect(() => { refreshUrgent(); }, [refreshUrgent]);
  useEffect(() => { refresh(); }, [refresh]);

  async function cancel(a) {
    setError(""); setNote("");
    try { await api(`/appointments/${a.id}/cancel`, { method: "POST" }); setNote(`Cancelled ${a.patient_name}'s appointment.`); }
    catch (e) { setError(e.message); }
    refresh();
  }

  async function markSeen(caseRow) {
    setError("");
    try {
      await api(`/urgent-cases/${caseRow.id}/seen`, { method: "POST" });
      setUrgent((rows) => rows.filter((row) => row.id !== caseRow.id));
    } catch (e) { setError(e.message); }
  }

  return (
    <>
      <section className="panel urgent-panel" aria-label="Urgent cases">
        <h2>Urgent cases</h2>
        {urgent.length === 0 && <p className="empty">No unseen urgent cases.</p>}
        {urgent.map((caseRow) => (
          <div className="urgent-case" key={caseRow.id}>
            <strong>{caseRow.patient_name}</strong>
            <span className="urgent-tag">{caseRow.category}</span>
            {caseRow.source === "chat" && <span className="urgent-tag">From chat</span>}
            <p>{caseRow.reason}</p>
            <p className="muted">{caseRow.why}</p>
            <button className="primary small" type="button" onClick={() => markSeen(caseRow)}>Mark seen</button>
          </div>
        ))}
      </section>
      <SearchDebug />
      <div>
        <PatientPicker patient={patient} onPick={setPatient} />
        {patient && doctors.length > 0 && (
          <BookingForm
            doctors={doctors}
            patientId={patient.id}
            onBooked={refresh}
            onAttempt={refreshUrgent}
          />
        )}
      </div>
      <section className="panel" aria-label="All appointments">
        <h2>Appointments</h2>
        <div className="grid filters">
          <label>Day<input type="date" value={date} disabled={allDays} onChange={(event) => setDate(event.target.value)} /></label>
          <label>Doctor
            <select
              value={doctorId}
              onChange={(event) => setDoctorId(event.target.value)}
            >
              <option value="">All doctors</option>
              {doctors.map((doctor) => <option key={doctor.id} value={doctor.id}>{doctor.name}</option>)}
            </select>
          </label>
          <label className="check"><input type="checkbox" checked={allDays} onChange={(event) => setAllDays(event.target.checked)} /> Show all days</label>
        </div>
        {error && <p className="refusal" role="alert">{error}</p>}
        {note && <p className="ok" role="status">{note}</p>}
        <AppointmentsTable rows={rows} show={["patient", "mobile", "doctor", "reason"]} empty="No appointments for this selection."
          actions={(a) => a.status === "booked" && <button className="link danger" onClick={() => cancel(a)}>Cancel</button>} />
      </section>
    </>
  );
}
