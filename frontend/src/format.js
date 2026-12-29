const pad = (n) => String(n).padStart(2, "0");
export const toDateStr = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };

export function clock(hhmm) {            // "13:10" -> "1:10 PM"
  const [h, m] = hhmm.split(":").map(Number);
  return `${((h + 11) % 12) + 1}:${pad(m)} ${h < 12 ? "AM" : "PM"}`;
}
export const timeOf = (iso) => clock(iso.slice(11, 16));
export function dayOf(iso) {             // "2026-11-09T..." -> "Mon 9 Nov 2026"
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", year: "numeric" });
}
export const minutesBetween = (a, b) => (new Date(b) - new Date(a)) / 60000;
