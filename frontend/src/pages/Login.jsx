import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useAuth } from "../auth";
import { ErrorBox } from "../hooks";

export default function Login({ invite }) {
  const { login, signup, acceptInvite } = useAuth();
  const [params] = useSearchParams();
  const [mode, setMode] = useState(invite ? "invite" : "login");
  const [f, setF] = useState({ email: "", password: "", company_name: "", first_name: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError(null);
    try {
      if (mode === "login") await login(f.email, f.password);
      else if (mode === "signup") await signup(f);
      else await acceptInvite({ token: params.get("token"), password: f.password, first_name: f.first_name });
    } catch (err) { setError(err); } finally { setBusy(false); }
  }

  return (
    <div className="auth">
      <form className="card" onSubmit={submit}>
        <h2>📦 StockFlow</h2>
        <h3>{{ login: "Sign in", signup: "Create your company", invite: "Accept invitation" }[mode]}</h3>
        {mode === "signup" && <label>Company name<input required value={f.company_name} onChange={set("company_name")} /></label>}
        {mode !== "login" && <label>Your name<input value={f.first_name} onChange={set("first_name")} /></label>}
        {mode !== "invite" && <label>Email<input type="email" required value={f.email} onChange={set("email")} /></label>}
        <label>Password<input type="password" required minLength={8} value={f.password} onChange={set("password")} /></label>
        <ErrorBox error={error} />
        <button className="primary" disabled={busy}>{busy ? "Please wait…" : "Continue"}</button>
        {mode !== "invite" && (
          <p className="small muted">
            {mode === "login" ? "New company? " : "Already registered? "}
            <a href="#" onClick={(e) => { e.preventDefault(); setMode(mode === "login" ? "signup" : "login"); setError(null); }}>
              {mode === "login" ? "Sign up" : "Sign in"}
            </a>
          </p>
        )}
        {mode === "login" && <p className="small muted">Demo: admin@acme.test / Demo@12345</p>}
      </form>
    </div>
  );
}
