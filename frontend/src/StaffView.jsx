import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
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
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Asha or 9000000001" />
        </label>
        <ul className="plain pick">
          {found.map((p) => <li key={p.id}><button className="link" onClick={() => onPick(p)}>{p.name}</button> <span className="muted">{p.mobile}</span></li>)}
          {found.length === 0 && <li className="muted">No match. Add a walk-in below.</li>}
        </ul>
        <form onSubmit={addWalkIn} className="grid">
          <label>Walk-in name<input value={fresh.name} onChange={(e) => setFresh({ ...fresh, name: e.target.value })} required /></label>
          <label>Mobile<input value={fresh.mobile} inputMode="numeric" onChange={(e) => setFresh({ ...fresh, mobile: e.target.value })} required /></label>
          <button>Add walk-in</button>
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

  const refresh = useCallback(() =>
    api("/appointments", { params: { date: allDays ? "" : date, doctor_id: doctorId } })
      .then(setRows).catch((e) => setError(e.message)), [date, doctorId, allDays]);
  useEffect(() => { api("/doctors").then(setDoctors).catch((e) => setError(e.message)); }, []);
  useEffect(() => { refresh(); }, [refresh]);

  async function cancel(a) {
    setError(""); setNote("");
    try { await api(`/appointments/${a.id}/cancel`, { method: "POST" }); setNote(`Cancelled ${a.patient_name}'s appointment.`); }
    catch (e) { setError(e.message); }
    refresh();
  }

  return (
    <div className="cols">
      <div>
        <PatientPicker patient={patient} onPick={setPatient} />
        {patient && doctors.length > 0 && <BookingForm doctors={doctors} patientId={patient.id} onBooked={refresh} />}
      </div>
      <section className="panel" aria-label="All appointments">
        <h2>Appointments</h2>
        <div className="grid filters">
          <label>Day<input type="date" value={date} disabled={allDays} onChange={(e) => setDate(e.target.value)} /></label>
          <label>Doctor
            <select value={doctorId} onChange={(e) => setDoctorId(e.target.value)}>
              <option value="">All doctors</option>
              {doctors.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          </label>
          <label className="check"><input type="checkbox" checked={allDays} onChange={(e) => setAllDays(e.target.checked)} /> Show all days</label>
        </div>
        {error && <p className="refusal" role="alert">{error}</p>}
        {note && <p className="ok" role="status">{note}</p>}
        <AppointmentsTable rows={rows} show={["patient", "mobile", "doctor"]} empty="No appointments for this selection."
          actions={(a) => a.status === "booked" && <button className="link danger" onClick={() => cancel(a)}>Cancel</button>} />
      </section>
    </div>
  );
}
