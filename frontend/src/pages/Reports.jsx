import { useState } from "react";
import { Async, Pager, dt, num, useFetch } from "../hooks";

function LowStock() {
  const [page, setPage] = useState(1);
  const { data, loading, error, reload } = useFetch("/reports/low-stock/", { page });
  return (
    <Async loading={loading} error={error} onRetry={reload} empty={data?.results.length === 0 && "🎉 No products at or below their reorder level."}>
      {data && <><div className="scroll"><table><thead><tr><th>SKU</th><th>Name</th><th>Total stock</th><th>Reorder level</th></tr></thead>
        <tbody>{data.results.map((p) => <tr key={p.id}><td>{p.sku}</td><td>{p.name}</td><td>{num(p.total_stock, 3)}</td><td>{num(p.reorder_level, 3)}</td></tr>)}</tbody></table></div>
        <Pager data={data} page={page} setPage={setPage} /></>}
    </Async>
  );
}

function Valuation() {
  const { data, loading, error, reload } = useFetch("/reports/valuation/");
  return (
    <Async loading={loading} error={error} onRetry={reload} empty={data?.items.length === 0 && "No stock on hand."}>
      {data && <><p><b>Total inventory value (weighted average cost): {num(data.total_value)}</b></p>
        <div className="scroll"><table><thead><tr><th>SKU</th><th>Name</th><th>Qty</th><th>Avg cost</th><th>Value</th></tr></thead>
          <tbody>{data.items.map((i) => <tr key={i.product}><td>{i.sku}</td><td>{i.name}</td><td>{num(i.quantity, 3)}</td><td>{num(i.avg_cost, 4)}</td><td>{num(i.value)}</td></tr>)}</tbody></table></div></>}
    </Async>
  );
}

function Summary() {
  const { data, loading, error, reload } = useFetch("/reports/stock-summary/");
  return (
    <Async loading={loading} error={error} onRetry={reload} empty={data?.results.length === 0 && "No stock in any warehouse."}>
      <div className="scroll"><table><thead><tr><th>Warehouse</th><th>SKUs</th><th>Units</th><th>Value</th></tr></thead>
        <tbody>{data?.results.map((r) => <tr key={r.warehouse}><td>{r.warehouse_name}</td><td>{r.sku_count}</td><td>{num(r.total_units, 3)}</td><td>{num(r.value)}</td></tr>)}</tbody></table></div>
    </Async>
  );
}

function History() {
  const [q, setQ] = useState({ type: "", date_from: "", date_to: "" });
  const [page, setPage] = useState(1);
  const { data, loading, error, reload } = useFetch("/reports/movements/", { ...q, page });
  const upd = (k) => (e) => { setQ({ ...q, [k]: e.target.value }); setPage(1); };
  return (
    <>
      <div className="filters">
        <select value={q.type} onChange={upd("type")}><option value="">All types</option>{["PURCHASE_IN", "SALE_OUT", "RETURN", "TRANSFER", "ADJUSTMENT"].map((t) => <option key={t}>{t}</option>)}</select>
        <input type="date" value={q.date_from} onChange={upd("date_from")} /><input type="date" value={q.date_to} onChange={upd("date_to")} />
      </div>
      <Async loading={loading} error={error} onRetry={reload} empty={data?.results.length === 0 && "No movements in this range."}>
        {data && <><div className="scroll"><table><thead><tr><th>When</th><th>Type</th><th>SKU</th><th>Qty</th><th>Unit cost</th><th>By</th></tr></thead>
          <tbody>{data.results.map((m) => <tr key={m.id}><td>{dt(m.created_at)}</td><td>{m.type}</td><td>{m.product_sku}</td><td>{num(m.quantity, 3)}</td><td>{num(m.unit_cost, 4)}</td><td>{m.created_by_email}</td></tr>)}</tbody></table></div>
          <Pager data={data} page={page} setPage={setPage} /></>}
      </Async>
    </>
  );
}

const TABS = { "Low stock": LowStock, Valuation, "Stock by warehouse": Summary, "Movement history": History };

export default function Reports() {
  const [tab, setTab] = useState("Low stock");
  const View = TABS[tab];
  return (
    <>
      <h1>Reports</h1>
      <div className="tabs">{Object.keys(TABS).map((t) => <button key={t} className={t === tab ? "active" : ""} onClick={() => setTab(t)}>{t}</button>)}</div>
      <View />
    </>
  );
}
