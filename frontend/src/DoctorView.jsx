import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import { addDays, dayOf, toDateStr } from "./format.js";
import AppointmentsTable from "./AppointmentsTable.jsx";

export default function DoctorView() {
  const [date, setDate] = useState(toDateStr(new Date()));
  const [rows, setRows] = useState([]);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [patientSummary, setPatientSummary] = useState(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [selectedAppointment, setSelectedAppointment] = useState(null);
  const [doctorNote, setDoctorNote] = useState("");

  const refresh = useCallback(() => api("/appointments", { params: { date } }).then(setRows).catch((e) => setError(e.message)), [date]);
  useEffect(() => { setError(""); setNote(""); refresh(); }, [refresh]);

  async function complete(a) {
    setError(""); setNote("");
    try {
      await api(`/appointments/${a.id}/complete`, {
        method: "POST",
        body: { doctor_note: doctorNote },
      });
      setNote(`Marked ${a.patient_name}'s visit as completed.`);
      setDoctorNote("");
      setSelectedAppointment(null);
      setPatientSummary(null);
    }
    catch (e) { setError(e.message); }
    refresh();
  }
  async function openPatient(a) {
    setError("");
    setPatientSummary(null);
    setSelectedAppointment(a);
    setDoctorNote("");
    setSummaryLoading(true);
    try {
      const data = await api(`/doctor/patients/${a.patient_id}/summary`, {
        params: { appointment_id: a.id },
      });
      setPatientSummary(data);
    } catch (e) {
      setError(e.message);
    } finally {
      setSummaryLoading(false);
    }
  }
  const step = (n) => setDate(toDateStr(addDays(new Date(date + "T00:00:00"), n)));

  return (
    <section className="panel wide" aria-label="My schedule">
      <h2>My schedule</h2>
      <div className="daybar">
        <button onClick={() => step(-1)} aria-label="Previous day">Previous</button>
        <input type="date" value={date} onChange={(event) => setDate(event.target.value)} aria-label="Day" />
        <button onClick={() => step(1)} aria-label="Next day">Next</button>
        <strong>{dayOf(date + "T00:00:00")}</strong>
      </div>
      {error && <p className="refusal" role="alert">{error}</p>}
      {note && <p className="ok" role="status">{note}</p>}
      <AppointmentsTable rows={rows} show={["patient", "reason"]} empty="Nothing booked for this day."
        actions={(a) => (
          <div className="doctor-actions">
            <button type="button" className="small" onClick={() => openPatient(a)}>Open patient</button>
            {a.status === "booked" && <button type="button" className="small" onClick={() => openPatient(a)}>Add note</button>}
          </div>
        )} />
      {selectedAppointment && (
        <section className="panel" aria-label="Patient summary and visit history">
          <h2>{selectedAppointment.patient_name}</h2>
          <p><strong>AI summary of recorded notes. Check the notes below.</strong></p>
          {summaryLoading && <p className="empty">Preparing summary...</p>}
          {patientSummary && (
            <>
              <p>{patientSummary.summary}</p>
              <p><strong>Today's reason:</strong> {patientSummary.appointment_reason || "Not recorded."}</p>
              <p><strong>Profile:</strong> {patientSummary.profile.age ? `${patientSummary.profile.age} years old` : "Age not recorded"}
                {patientSummary.profile.general_health && `; ${patientSummary.profile.general_health}`}
                {patientSummary.profile.allergies && `; allergies: ${patientSummary.profile.allergies}`}
              </p>
              <h3>Past notes</h3>
              {patientSummary.history.length === 0
                ? <p className="empty">No previous visits on record.</p>
                : <ul className="visit-notes">
                    {patientSummary.history.map((visit, index) => (
                      <li key={`${visit.date}-${index}`}>
                        <strong>{visit.date} · {visit.doctor} · {visit.speciality}</strong>
                        {visit.reason && <p><span className="muted">Reason:</span> {visit.reason}</p>}
                        <p>{visit.doctor_note || "No note recorded."}</p>
                      </li>
                    ))}
                  </ul>}
            </>
          )}
          {selectedAppointment.status === "booked" && (
            <form onSubmit={(event) => { event.preventDefault(); complete(selectedAppointment); }}>
              <label>Doctor note (required)
                <textarea
                  value={doctorNote}
                  onChange={(event) => setDoctorNote(event.target.value)}
                  rows={3}
                  required
                  maxLength={2000}
                />
              </label>
              <button type="submit" className="primary small" disabled={!doctorNote.trim()}>
                Save note and complete visit
              </button>
            </form>
          )}
        </section>
      )}
    </section>
  );
}
