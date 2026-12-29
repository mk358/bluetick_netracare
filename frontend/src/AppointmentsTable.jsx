import { dayOf, timeOf } from "./format.js";

export default function AppointmentsTable({ rows, show = [], actions, empty = "No appointments." }) {
  if (!rows.length) return <p className="empty">{empty}</p>;
  const has = (c) => show.includes(c);
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>When</th>
            {has("patient") && <th>Patient</th>}
            {has("mobile") && <th>Mobile</th>}
            {has("doctor") && <th>Doctor</th>}
            {has("reason") && <th>Reason</th>}
            <th>Visit</th>
            <th>Status</th>
            {actions && <th><span className="sr">Actions</span></th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((a) => (
            <tr key={a.id} className={a.status}>
              <td>{dayOf(a.start_at)}<br /><span className="muted">{timeOf(a.start_at)} to {timeOf(a.end_at)}</span></td>
              {has("patient") && <td>{a.patient_name}</td>}
              {has("mobile") && <td>{a.patient_mobile}</td>}
              {has("doctor") && <td style={{ whiteSpace: "nowrap" }}>{a.doctor_name}</td>}
              {has("reason") && <td>{a.reason || "Not recorded."}</td>}
              <td>
                {a.speciality}<br />
                <span className="muted">{a.visit_type === "new" ? "New consultation" : "Follow-up"}</span>
                {a.is_urgent && <><br /><span className="urgent-tag">Urgent</span></>}
              </td>
              <td>
                <span className={"status " + a.status}>
                  {a.status}{a.status === "cancelled" && a.cancelled_by ? ` by ${a.cancelled_by}` : ""}
                </span>
              </td>
              {actions && <td className="act">{actions(a)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
