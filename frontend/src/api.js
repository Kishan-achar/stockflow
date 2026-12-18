// Thin fetch wrapper: attaches the access token, transparently refreshes it once on 401, retries.
const BASE = import.meta.env.VITE_API_URL || "http://localhost:8000/api/v1";
const KEY = "stockflow.auth";

export const store = {
  get: () => { try { return JSON.parse(localStorage.getItem(KEY)); } catch { return null; } },
  set: (v) => localStorage.setItem(KEY, JSON.stringify(v)),
  clear: () => localStorage.removeItem(KEY),
};

export class ApiError extends Error {
  constructor(status, body) {
    const err = body?.error;
    super(err?.message || `Request failed (${status})`);
    this.status = status;
    this.details = err?.details || null;
  }
  // Flatten DRF field errors into readable lines.
  get lines() {
    const d = this.details;
    if (!d) return [this.message];
    if (Array.isArray(d)) return d.map(String);
    return Object.entries(d).map(([k, v]) => `${k}: ${[].concat(v).join(" ")}`);
  }
}

let refreshing = null;
let onLogout = () => {};
export const setLogoutHandler = (fn) => { onLogout = fn; };

async function refreshAccess() {
  const auth = store.get();
  if (!auth?.refresh) throw new Error("no refresh");
  // De-duplicate concurrent refreshes (refresh tokens rotate, a second use would fail).
  refreshing ||= fetch(`${BASE}/auth/refresh/`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh: auth.refresh }),
  }).then(async (r) => {
    if (!r.ok) throw new Error("refresh failed");
    const d = await r.json();
    store.set({ ...store.get(), access: d.access, refresh: d.refresh || auth.refresh });
    return d.access;
  }).finally(() => { refreshing = null; });
  return refreshing;
}

export async function api(path, { method = "GET", body, params, auth = true } = {}) {
  const qs = params ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v != null)) : "";
  const doFetch = (token) => fetch(`${BASE}${path}${qs}`, {
    method,
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  let res = await doFetch(auth ? store.get()?.access : null);
  if (res.status === 401 && auth && store.get()?.refresh) {
    try { res = await doFetch(await refreshAccess()); } catch { store.clear(); onLogout(); throw new ApiError(401, { error: { message: "Session expired" } }); }
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data);
  return data;
}
