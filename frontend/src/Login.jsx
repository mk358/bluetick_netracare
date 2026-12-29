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
    <main className="login-page">
      <aside className="clinic-visual">
        <div className="visual-copy">
          <p className="visual-eyebrow">NETRACARE EYE CLINIC</p>
          <h2>Care that keeps your world in focus.</h2>
          <p>Thoughtful eye care, with a clearer view at every visit.</p>
        </div>
        <svg className="eye-art" viewBox="0 0 540 360" aria-hidden="true">
          <path
            className="eye-shape"
            d="M55 180C105 102 182 55 270 55s165 47 215 125c-50 78-127 125-215 125S105 258 55 180Z"
          />
          <circle cx="270" cy="180" r="94" className="iris-ring" />
          <circle cx="270" cy="180" r="76" className="iris" />
          <circle cx="270" cy="180" r="39" className="pupil" />
          <circle cx="245" cy="151" r="15" className="eye-glint" />
        </svg>
      </aside>
      <section className="login">
        <h1>NetraCare</h1>
        <p className="lede">Book, manage and review eye-clinic appointments.</p>
        <div className="tabs" role="tablist" aria-label="Login role">
          {ROLES.map(([value, label]) => (
            <button
              key={value}
              type="button"
              role="tab"
              aria-selected={role === value}
              className={role === value ? "on" : ""}
              onClick={() => { setRole(value); setError(""); }}
            >
              {label}
            </button>
          ))}
        </div>
        <form onSubmit={submit}>
          {role === "patient" && (<>
            <label>Mobile number
              <input
                type="tel"
                value={mobile}
                onChange={(event) => setMobile(event.target.value)}
                autoComplete="tel"
                required
                placeholder="9000000001"
              />
            </label>
            <label>Your name
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                autoComplete="name"
                required
              />
            </label>
            <p className="hint">New here? Enter your mobile number and name and we'll create your record.</p>
          </>)}
          {role === "doctor" && (
            <label>Your name
              <select value={doctorId} onChange={(event) => setDoctorId(event.target.value)} required>
                {doctors.map((doctor) => <option key={doctor.id} value={doctor.id}>{doctor.name}</option>)}
              </select>
            </label>
          )}
          {role === "staff" && (
            <label>Your name
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                required
              />
            </label>
          )}
          {error && <p className="refusal" role="alert">{error}</p>}
          <button type="submit" className="primary login-submit" disabled={busy}>
            {busy ? "Logging in…" : "Log in"}
          </button>
        </form>
        <p className="fine">Classroom project: logins are not real security. All data is synthetic.</p>
      </section>
    </main>
  );
}
