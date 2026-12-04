import { useEffect, useState } from "react";
import { api } from "./api.js";

const ROLES = [["patient", "Patient"], ["doctor", "Doctor"], ["staff", "Staff"]];

export default function Login({ onLogin, notice }) {
  const [role, setRole] = useState("patient");
  const [name, setName] = useState("");
  const [mobile, setMobile] = useState("");
  const [doctorId, setDoctorId] = useState("");
  const [doctors, setDoctors] = useState([]);
  const [error, setError] = useState(notice);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api("/doctors/public").then((d) => { setDoctors(d); if (d[0]) setDoctorId(String(d[0].id)); })
      .catch((e) => setError(e.message));
  }, []);

  async function submit(e) {
    e.preventDefault(); setError(""); setBusy(true);
    try {
      const body = role === "patient" ? { role, name, mobile }
        : role === "doctor" ? { role, doctor_id: Number(doctorId) } : { role, name };
      onLogin(await api("/login", { method: "POST", body }));
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }

  return (
    <div className="login">
      <h1>NetraCare</h1>
      <p className="lede">Book, manage and review eye-clinic appointments.</p>
      <div className="tabs" role="tablist" aria-label="I am a">
        {ROLES.map(([r, label]) => (
          <button key={r} role="tab" aria-selected={role === r} className={role === r ? "on" : ""}
                  onClick={() => { setRole(r); setError(""); }}>{label}</button>
        ))}
      </div>
      <form onSubmit={submit}>
        {role === "patient" && (<>
          <label>Mobile number
            <input value={mobile} onChange={(e) => setMobile(e.target.value)} inputMode="numeric" autoComplete="tel" placeholder="9000000001" required />
          </label>
          <label>Your name
            <input value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" required />
          </label>
          <p className="hint">New here? Enter your mobile number and name and we'll create your record.</p>
        </>)}
        {role === "doctor" && (
          <label>Your name
            <select value={doctorId} onChange={(e) => setDoctorId(e.target.value)}>
              {doctors.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          </label>
        )}
        {role === "staff" && (
          <label>Your name
            <input value={name} onChange={(e) => setName(e.target.value)} required />
          </label>
        )}
        {error && <p className="refusal" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{busy ? "Logging in…" : "Log in"}</button>
      </form>
      <p className="fine">Classroom project: logins are not real security. All data is synthetic.</p>
    </div>
  );
}
