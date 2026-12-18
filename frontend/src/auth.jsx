import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, setLogoutHandler, store } from "./api";

const Ctx = createContext(null);
export const useAuth = () => useContext(Ctx);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(store.get()?.user || null);

  const logout = useCallback(() => { store.clear(); setUser(null); }, []);
  useEffect(() => setLogoutHandler(logout), [logout]);

  const accept = (d) => { store.set({ access: d.access, refresh: d.refresh, user: d.user }); setUser(d.user); };
  const login = async (email, password) => accept(await api("/auth/login/", { method: "POST", body: { email, password }, auth: false }));
  const signup = async (body) => accept(await api("/auth/signup/", { method: "POST", body, auth: false }));
  const acceptInvite = async (body) => accept(await api("/auth/accept-invite/", { method: "POST", body, auth: false }));
  const signOut = async () => {
    try { await api("/auth/logout/", { method: "POST", body: { refresh: store.get()?.refresh } }); } catch { /* ignore */ }
    logout();
  };

  const role = user?.role;
  // UI-only convenience; the backend enforces every one of these.
  const can = {
    writeCatalog: role === "ADMIN" || role === "MANAGER",
    reports: role === "ADMIN" || role === "MANAGER",
    users: role === "ADMIN",
    transfers: role === "ADMIN" || role === "MANAGER",
  };
  return <Ctx.Provider value={{ user, can, login, signup, acceptInvite, signOut }}>{children}</Ctx.Provider>;
}
