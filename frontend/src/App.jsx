import { useEffect, useState } from "react";
import { setToken, setUnauthorizedHandler } from "./api.js";
import Login from "./Login.jsx";
import PatientView from "./PatientView.jsx";
import StaffView from "./StaffView.jsx";
import DoctorView from "./DoctorView.jsx";

const KEY = "netracare.user";

export default function App() {
  const [user, setUser] = useState(() => {
    try {
      const u = JSON.parse(sessionStorage.getItem(KEY));
      if (u) setToken(u.token);
      return u;
    } catch { return null; }
  });
  const [notice, setNotice] = useState("");

  function signIn(u) { setToken(u.token); sessionStorage.setItem(KEY, JSON.stringify(u)); setNotice(""); setUser(u); }
  function signOut(msg = "") { setToken(null); sessionStorage.removeItem(KEY); setNotice(msg); setUser(null); }
  useEffect(() => setUnauthorizedHandler(() => signOut("Your session ended. Please log in again.")), []);

  if (!user) return <Login onLogin={signIn} notice={notice} />;

  const View = { patient: PatientView, staff: StaffView, doctor: DoctorView }[user.role];
  return (
    <>
      <header className="topbar">
        <strong className="brand">NetraCare</strong>
        <span className="who">{user.name} <span className="role">{user.role}</span></span>
        <button className="link" onClick={() => signOut()}>Log out</button>
      </header>
      <main><View user={user} /></main>
    </>
  );
}
