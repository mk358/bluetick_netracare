import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import { addDays, dayOf, toDateStr } from "./format.js";
import AppointmentsTable from "./AppointmentsTable.jsx";

export default function DoctorView() {
  const [date, setDate] = useState(toDateStr(new Date()));
  const [rows, setRows] = useState([]);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");

  const refresh = useCallback(() => api("/appointments", { params: { date } }).then(setRows).catch((e) => setError(e.message)), [date]);
  useEffect(() => { setError(""); setNote(""); refresh(); }, [refresh]);

  async function complete(a) {
    setError(""); setNote("");
    try { await api(`/appointments/${a.id}/complete`, { method: "POST" }); setNote(`Marked ${a.patient_name}'s visit as completed.`); }
    catch (e) { setError(e.message); }
    refresh();
  }
  const step = (n) => setDate(toDateStr(addDays(new Date(date + "T00:00:00"), n)));

  return (
    <section className="panel wide" aria-label="My schedule">
      <h2>My schedule</h2>
      <div className="daybar">
        <button onClick={() => step(-1)} aria-label="Previous day">Previous</button>
        <input type="date" value={date} onChange={(e) => setDate(e.target.value)} aria-label="Day" />
        <button onClick={() => step(1)} aria-label="Next day">Next</button>
        <strong>{dayOf(date + "T00:00:00")}</strong>
      </div>
      {error && <p className="refusal" role="alert">{error}</p>}
      {note && <p className="ok" role="status">{note}</p>}
      <AppointmentsTable rows={rows} show={["patient"]} empty="Nothing booked for this day."
        actions={(a) => a.status === "booked" && <button className="primary small" onClick={() => complete(a)}>Mark completed</button>} />
    </section>
  );
}
