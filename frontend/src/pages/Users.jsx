import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Async, ErrorBox, dt, useFetch } from "../hooks";

const ROLES = ["ADMIN", "MANAGER", "STAFF"];

export default function Users() {
  const { user: me } = useAuth();
  const users = useFetch("/users/", { page_size: 100 });
  const invites = useFetch("/invites/", { page_size: 100 });
  const company = useFetch("/company/");
  const [inv, setInv] = useState({ email: "", role: "STAFF" });
  const [link, setLink] = useState("");
  const [error, setError] = useState(null);

  const patch = async (id, body) => { setError(null); try { await api(`/users/${id}/`, { method: "PATCH", body }); users.reload(); } catch (e) { setError(e); } };
  async function invite(e) {
    e.preventDefault(); setError(null); setLink("");
    try { const r = await api("/invites/", { method: "POST", body: inv }); setLink(r.invite_link); setInv({ ...inv, email: "" }); invites.reload(); }
    catch (err) { setError(err); }
  }
  const toggleNeg = async (v) => { try { await api("/company/", { method: "PATCH", body: { allow_negative_stock: v } }); company.reload(); } catch (e) { setError(e); } };

  return (
    <>
      <h1>Users</h1>
      <ErrorBox error={error} />
      <Async loading={users.loading} error={users.error} onRetry={users.reload}>
        <div className="scroll"><table><thead><tr><th>Email</th><th>Name</th><th>Role</th><th>Status</th><th></th></tr></thead>
          <tbody>{users.data?.results.map((u) => (
            <tr key={u.id} className={u.is_active ? "" : "dim"}><td>{u.email}</td><td>{u.first_name} {u.last_name}</td>
              <td><select disabled={u.id === me.id} value={u.role} onChange={(e) => patch(u.id, { role: e.target.value })}>{ROLES.map((r) => <option key={r}>{r}</option>)}</select></td>
              <td>{u.is_active ? "Active" : "Deactivated"}</td>
              <td>{u.id !== me.id && <button className="ghost" onClick={() => patch(u.id, { is_active: !u.is_active })}>{u.is_active ? "Deactivate" : "Reactivate"}</button>}</td></tr>))}</tbody></table></div>
      </Async>

      <h3>Invite a user</h3>
      <form className="filters" onSubmit={invite}>
        <input type="email" required placeholder="email@company.com" value={inv.email} onChange={(e) => setInv({ ...inv, email: e.target.value })} />
        <select value={inv.role} onChange={(e) => setInv({ ...inv, role: e.target.value })}>{ROLES.map((r) => <option key={r}>{r}</option>)}</select>
        <button className="primary">Send invite</button>
      </form>
      {link && <div className="ok">Invite link (also logged by the server): <code>{link}</code></div>}
      <Async loading={invites.loading} error={invites.error} empty={invites.data?.results.length === 0 && "No invites yet."}>
        <div className="scroll"><table><thead><tr><th>Email</th><th>Role</th><th>Status</th><th>Expires</th></tr></thead>
          <tbody>{invites.data?.results.map((i) => <tr key={i.id}><td>{i.email}</td><td>{i.role}</td><td>{i.status}</td><td>{dt(i.expires_at)}</td></tr>)}</tbody></table></div>
      </Async>

      <h3>Company settings</h3>
      <label className="check"><input type="checkbox" checked={!!company.data?.allow_negative_stock} onChange={(e) => toggleNeg(e.target.checked)} /> Allow negative stock</label>
    </>
  );
}
