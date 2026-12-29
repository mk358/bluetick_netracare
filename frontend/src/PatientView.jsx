import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import BookingForm from "./BookingForm.jsx";
import AppointmentsTable from "./AppointmentsTable.jsx";
import ChatPanel from "./ChatPanel.jsx";

export default function PatientView() {
  const [doctors, setDoctors] = useState([]);
  const [mine, setMine] = useState([]);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [fact, setFact] = useState("");
  const [caveat, setCaveat] = useState("");
  const [factLoading, setFactLoading] = useState(false);

  const refresh = useCallback(() => api("/appointments").then(setMine).catch((e) => setError(e.message)), []);
  useEffect(() => { api("/doctors").then(setDoctors).catch((e) => setError(e.message)); refresh(); }, [refresh]);
  useEffect(() => {
    api("/fact-of-the-day")
      .then((data) => { setFact(data.fact); setCaveat(data.caveat); })
      .catch((e) => setError(e.message));
  }, []);

  async function refreshFact() {
    setFactLoading(true);
    try {
      const data = await api("/fact-of-the-day", { params: { previous: fact } });
      setFact(data.fact);
      setCaveat(data.caveat);
    } catch (e) {
      setError(e.message);
    } finally {
      setFactLoading(false);
    }
  }

  async function cancel(a) {
    setError(""); setNote("");
    try { await api(`/appointments/${a.id}/cancel`, { method: "POST" }); setNote("Appointment cancelled."); }
    catch (e) { setError(e.message); }   // "Please contact Staff. ..." when inside 2 hours
    refresh();
  }

  return (
    <div className="cols">
      <div>
        <section className="panel" aria-label="Fact of the Day">
          <h2>Fact of the Day</h2>
          {fact && <p>{fact}</p>}
          {caveat && <p className="muted">{caveat}</p>}
          <button type="button" className="link" onClick={refreshFact} disabled={factLoading}>
            {factLoading ? "Refreshing..." : "Refresh"}
          </button>
        </section>
        {doctors.length > 0 && <BookingForm doctors={doctors} onBooked={refresh} />}
        <section className="panel">
          <h2>Our doctors</h2>
          <ul className="plain">
            {doctors.map((d) => <li key={d.id}><strong>{d.name}</strong> <span className="muted">{d.specialities.join(", ")}</span></li>)}
          </ul>
        </section>
      </div>
      <section className="panel" aria-label="My appointments">
        <h2>My appointments</h2>
        {error && <p className="refusal" role="alert">{error}</p>}
        {note && <p className="ok" role="status">{note}</p>}
        <AppointmentsTable rows={mine} show={["doctor"]} empty="You have no appointments yet. Pick a doctor and a time to book one."
          actions={(a) => a.status === "booked" && <button className="link danger" onClick={() => cancel(a)}>Cancel</button>} />
      </section>
      <ChatPanel />
    </div>
  );
}
