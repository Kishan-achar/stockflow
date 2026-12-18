import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Async, ErrorBox, Pager, dt, num, useFetch } from "../hooks";

const TYPES = ["PURCHASE_IN", "SALE_OUT", "RETURN", "TRANSFER", "ADJUSTMENT"];
const NEED = { PURCHASE_IN: ["to", "cost", "supplier"], SALE_OUT: ["from"], RETURN: ["to"], TRANSFER: ["from", "to"], ADJUSTMENT: ["from", "to"] };

function MovementForm({ onDone }) {
  const { can } = useAuth();
  const products = useFetch("/products/", { is_active: "true", page_size: 200, ordering: "sku" });
  const warehouses = useFetch("/warehouses/", { is_active: "true", page_size: 100 });
  const suppliers = useFetch("/suppliers/", { page_size: 100 });
  const [f, setF] = useState({ type: "PURCHASE_IN", product: "", from_warehouse: "", to_warehouse: "", supplier: "", quantity: "", unit_cost: "", reference: "", note: "" });
  const [error, setError] = useState(null);
  const [ok, setOk] = useState("");
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const need = NEED[f.type];
  const types = can.transfers ? TYPES : TYPES.filter((t) => t !== "TRANSFER" && t !== "ADJUSTMENT");
  const Wh = ({ k, label }) => (
    <label>{label}<select required={f.type !== "ADJUSTMENT"} value={f[k]} onChange={set(k)}>
      <option value="">—</option>{warehouses.data?.results.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}</select></label>
  );
  async function submit(e) {
    e.preventDefault(); setError(null); setOk("");
    const body = { type: f.type, product: +f.product, quantity: f.quantity, reference: f.reference, note: f.note };
    if (need.includes("from") && f.from_warehouse) body.from_warehouse = +f.from_warehouse;
    if (need.includes("to") && f.to_warehouse) body.to_warehouse = +f.to_warehouse;
    if (need.includes("cost")) body.unit_cost = f.unit_cost;
    if (need.includes("supplier") && f.supplier) body.supplier = +f.supplier;
    try { await api("/movements/", { method: "POST", body }); setOk("Movement recorded."); setF({ ...f, quantity: "", reference: "", note: "" }); onDone(); }
    catch (err) { setError(err); }
  }
  return (
    <form className="card grid3" onSubmit={submit}>
      <label>Type<select value={f.type} onChange={set("type")}>{types.map((t) => <option key={t}>{t}</option>)}</select></label>
      <label>Product<select required value={f.product} onChange={set("product")}><option value="">—</option>
        {products.data?.results.map((p) => <option key={p.id} value={p.id}>{p.sku} — {p.name}</option>)}</select></label>
      <label>Quantity<input type="number" required min="0.001" step="0.001" value={f.quantity} onChange={set("quantity")} /></label>
      {need.includes("from") && <Wh k="from_warehouse" label={f.type === "ADJUSTMENT" ? "Decrease in (from)" : "From warehouse"} />}
      {need.includes("to") && <Wh k="to_warehouse" label={f.type === "ADJUSTMENT" ? "Increase in (to)" : "To warehouse"} />}
      {need.includes("cost") && <label>Unit cost<input type="number" required min="0" step="0.0001" value={f.unit_cost} onChange={set("unit_cost")} /></label>}
      {need.includes("supplier") && <label>Supplier<select value={f.supplier} onChange={set("supplier")}><option value="">—</option>
        {suppliers.data?.results.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>}
      <label>Reference #<input value={f.reference} onChange={set("reference")} /></label>
      <label>Note<input value={f.note} onChange={set("note")} /></label>
      <div className="full">
        {f.type === "ADJUSTMENT" && <p className="small muted">Adjustment: choose exactly one warehouse — “from” removes stock, “to” adds stock.</p>}
        <ErrorBox error={error} />{ok && <div className="ok">{ok}</div>}<button className="primary">Record movement</button>
      </div>
    </form>
  );
}

export default function Movements() {
  const [q, setQ] = useState({ type: "", date_from: "", date_to: "", search: "" });
  const [page, setPage] = useState(1);
  const { data, loading, error, reload } = useFetch("/movements/", { ...q, page });
  const upd = (k) => (e) => { setQ({ ...q, [k]: e.target.value }); setPage(1); };
  return (
    <>
      <h1>Stock movements</h1>
      <MovementForm onDone={reload} />
      <h3>History</h3>
      <div className="filters">
        <select value={q.type} onChange={upd("type")}><option value="">All types</option>{TYPES.map((t) => <option key={t}>{t}</option>)}</select>
        <input type="date" value={q.date_from} onChange={upd("date_from")} /><input type="date" value={q.date_to} onChange={upd("date_to")} />
        <input placeholder="Search ref / SKU" value={q.search} onChange={upd("search")} />
      </div>
      <Async loading={loading} error={error} onRetry={reload} empty={data?.results.length === 0 && "No movements found."}>
        {data && <><div className="scroll"><table>
          <thead><tr><th>When</th><th>Type</th><th>Product</th><th>Qty</th><th>Unit cost</th><th>From → To</th><th>Ref</th><th>By</th></tr></thead>
          <tbody>{data.results.map((m) => (
            <tr key={m.id}><td>{dt(m.created_at)}</td><td><span className="badge">{m.type}</span></td><td>{m.product_sku}</td><td>{num(m.quantity, 3)}</td>
              <td>{num(m.unit_cost, 4)}</td><td>{m.from_warehouse_name || "—"} → {m.to_warehouse_name || "—"}</td><td>{m.reference}</td><td>{m.created_by_email}</td></tr>))}</tbody></table></div>
          <Pager data={data} page={page} setPage={setPage} /></>}
      </Async>
    </>
  );
}
