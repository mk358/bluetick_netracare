// One place that talks to the backend. Every refusal becomes an Error whose
// message is the plain-words text from the API, ready to show on screen.
let token = null;
let onUnauthorized = () => {};

export const setToken = (t) => { token = t; };
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn; };

function messageFrom(body, status) {
  const d = body && body.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((e) => e.msg).join(" ");
  return status >= 500 ? "Something went wrong on our side. Please try again." : "Request failed.";
}

export async function api(path, { method = "GET", body, params } = {}) {
  const qs = params ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v != null)) : "";
  let res;
  try {
    res = await fetch(`http://127.0.0.1:8080${path}${qs}`, {
      method,
      headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("Can't reach the clinic server. Is the backend running on port 8080?");
  }
  const data = await res.json().catch(() => null);
  if (res.status === 401 && token) { onUnauthorized(); }
  if (!res.ok) {
    const error = new Error(messageFrom(data, res.status));
    if (data?.emergency_response) error.emergencyResponse = data.emergency_response;
    throw error;
  }
  return data;
}
