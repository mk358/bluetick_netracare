import { useEffect, useMemo, useState } from "react";
import { api } from "./api.js";
import { addDays, clock, toDateStr } from "./format.js";

// Used by patients (patientId undefined) and by staff (patientId = chosen patient).
export default function BookingForm({ doctors, patientId, onBooked, onAttempt }) {
  const today = useMemo(() => new Date(), []);
  const [doctorId, setDoctorId] = useState(doctors[0]?.id ?? "");
  const doctor = doctors.find((d) => d.id === Number(doctorId));
  const [speciality, setSpeciality] = useState("");
  const [visitType, setVisitType] = useState("new");
  const [date, setDate] = useState(toDateStr(addDays(today, 1)));
  const [slots, setSlots] = useState(null);       // {slots, message, duration_minutes}
  const [picked, setPicked] = useState("");
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const [busy, setBusy] = useState(false);
  const [reason, setReason] = useState("");
  const [emergency, setEmergency] = useState("");

  useEffect(() => { setSpeciality(doctor?.specialities[0] ?? ""); }, [doctorId]); // eslint-disable-line

  function loadSlots() {
    if (!doctorId || !date) return;
    api("/slots", { params: { doctor_id: doctorId, date, visit_type: visitType } })
      .then((s) => { setSlots(s); setPicked(""); })
      .catch((e) => { setSlots(null); setError(e.message); });
  }
  useEffect(() => { setError(""); setDone(""); loadSlots(); }, [doctorId, date, visitType]); // eslint-disable-line

  async function book() {
    setError(""); setDone(""); setEmergency(""); setBusy(true);
    try {
      const a = await api("/appointments", { method: "POST",
        body: { doctor_id: Number(doctorId), speciality, visit_type: visitType,
                start_at: `${date}T${picked}:00`, patient_id: patientId, reason } });
      if (a.emergency_response) setEmergency(a.emergency_response);
      setDone(`Booked: ${doctor.name}, ${speciality}, ${clock(picked)} (${slots.duration_minutes} minutes).`);
      onBooked?.(a);
    } catch (e) {
      setError(e.message);
      if (e.emergencyResponse) setEmergency(e.emergencyResponse);
    }
    finally { setBusy(false); loadSlots(); onAttempt?.(); }
  }

  const morning = (slots?.slots ?? []).filter((t) => t < "13:00");
  const afternoon = (slots?.slots ?? []).filter((t) => t >= "13:00");
  const Chips = ({ list }) => list.map((t) => (
    <button
      key={t}
      type="button"
      className={`chip${picked === t ? " on" : ""}`}
      aria-pressed={picked === t}
      onClick={() => setPicked(t)}
    >
      {clock(t)}
    </button>
  ));

  return (
    <section className="panel" aria-label="Book an appointment">
      <h2>Book an appointment</h2>
      <div className="grid">
        <label>Doctor
          <select value={doctorId} onChange={(event) => setDoctorId(event.target.value)}>
            {doctors.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
        </label>
        <label>Speciality
          <select value={speciality} onChange={(event) => setSpeciality(event.target.value)}>
            {(doctor?.specialities ?? []).map((item) => <option key={item} value={item}>{item}</option>)}
          </select>
        </label>
        <label>Visit
          <select value={visitType} onChange={(event) => setVisitType(event.target.value)}>
            <option value="new">New (20 min)</option>
            <option value="followup">Follow-up (10 min)</option>
          </select>
        </label>
        <label>Date
          <input
            type="date"
            value={date}
            min={toDateStr(today)}
            max={toDateStr(addDays(today, 30))}
            onChange={(event) => setDate(event.target.value)}
          />
        </label>
      </div>
      <label>What is the reason for your visit?
        <textarea
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          rows={3}
          placeholder="Describe the reason for this visit"
          maxLength={300}
          required
        />
      </label>

      <h3>Free times</h3>
      {slots && slots.slots.length === 0 && <p className="empty">{slots.message}</p>}
      {morning.length > 0 && <><p className="session">Morning</p><div className="chips"><Chips list={morning} /></div></>}
      {afternoon.length > 0 && <><p className="session">Afternoon</p><div className="chips"><Chips list={afternoon} /></div></>}

      {emergency && <p className="refusal emergency" role="alert">{emergency}</p>}
      {error && <p className="refusal" role="alert">{error}</p>}
      {done && <p className="ok" role="status">{done}</p>}
      <button className="primary booking-submit" disabled={!picked || !reason.trim() || busy} onClick={book}>
        {picked ? `Book ${clock(picked)}` : "Pick a time to book"}
      </button>
    </section>
  );
}
