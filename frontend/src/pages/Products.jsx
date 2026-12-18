import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Async, ErrorBox, Modal, Pager, num, useFetch } from "../hooks";

const EMPTY = { sku: "", name: "", category: "", unit: "pcs", cost_price: "0", selling_price: "0", reorder_level: "0", barcode: "", is_active: true };

function ProductForm({ initial, onDone, onClose }) {
  const [f, setF] = useState({ ...EMPTY, ...initial });
  const [error, setError] = useState(null);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  async function submit(e) {
    e.preventDefault(); setError(null);
    try {
      const body = { sku: f.sku, name: f.name, category: f.category, unit: f.unit, cost_price: f.cost_price, selling_price: f.selling_price, reorder_level: f.reorder_level, barcode: f.barcode, is_active: f.is_active };
      await api(f.id ? `/products/${f.id}/` : "/products/", { method: f.id ? "PATCH" : "POST", body });
      onDone();
    } catch (err) { setError(err); }
  }
  return (
    <Modal title={f.id ? "Edit product" : "New product"} onClose={onClose}>
      <form className="grid2" onSubmit={submit}>
        <label>SKU<input required value={f.sku} onChange={set("sku")} /></label>
        <label>Name<input required value={f.name} onChange={set("name")} /></label>
        <label>Category<input value={f.category} onChange={set("category")} /></label>
        <label>Unit<input required value={f.unit} onChange={set("unit")} /></label>
        <label>Cost price<input type="number" step="0.01" min="0" value={f.cost_price} onChange={set("cost_price")} /></label>
        <label>Selling price<input type="number" step="0.01" min="0" value={f.selling_price} onChange={set("selling_price")} /></label>
        <label>Reorder level<input type="number" step="0.001" min="0" value={f.reorder_level} onChange={set("reorder_level")} /></label>
        <label>Barcode<input value={f.barcode} onChange={set("barcode")} /></label>
        <label className="check"><input type="checkbox" checked={f.is_active} onChange={set("is_active")} /> Active</label>
        <div className="full"><ErrorBox error={error} /><button className="primary">Save</button></div>
      </form>
    </Modal>
  );
}

export default function Products() {
  const { can } = useAuth();
  const [q, setQ] = useState({ search: "", category: "", low_stock: "", ordering: "sku" });
  const [page, setPage] = useState(1);
  const [edit, setEdit] = useState(null);
  const { data, loading, error, reload } = useFetch("/products/", { ...q, page });
  const upd = (k) => (e) => { setQ({ ...q, [k]: e.target.type === "checkbox" ? (e.target.checked ? "true" : "") : e.target.value }); setPage(1); };
  return (
    <>
      <div className="row between"><h1>Products</h1>{can.writeCatalog && <button className="primary" onClick={() => setEdit({})}>+ New product</button>}</div>
      <div className="filters">
        <input placeholder="Search SKU / name / barcode" value={q.search} onChange={upd("search")} />
        <input placeholder="Category" value={q.category} onChange={upd("category")} />
        <select value={q.ordering} onChange={upd("ordering")}>
          <option value="sku">Sort: SKU</option><option value="name">Name</option><option value="total_stock">Stock ↑</option><option value="-total_stock">Stock ↓</option>
        </select>
        <label className="check"><input type="checkbox" checked={q.low_stock === "true"} onChange={upd("low_stock")} /> Low stock only</label>
      </div>
      <Async loading={loading} error={error} onRetry={reload} empty={data?.results.length === 0 && "No products match."}>
        {data && <><div className="scroll"><table>
          <thead><tr><th>SKU</th><th>Name</th><th>Category</th><th>Unit</th><th>Cost</th><th>Price</th><th>Stock</th><th>Reorder</th><th></th></tr></thead>
          <tbody>{data.results.map((p) => (
            <tr key={p.id} className={p.is_active ? "" : "dim"}>
              <td>{p.sku}</td><td>{p.name}</td><td>{p.category}</td><td>{p.unit}</td><td>{num(p.avg_cost)}</td><td>{num(p.selling_price)}</td>
              <td>{num(p.total_stock, 3)} {p.is_low_stock && <span className="badge warn">LOW</span>}</td><td>{num(p.reorder_level, 3)}</td>
              <td>{can.writeCatalog && <button className="ghost" onClick={() => setEdit(p)}>Edit</button>}</td>
            </tr>))}</tbody></table></div><Pager data={data} page={page} setPage={setPage} /></>}
      </Async>
      {edit && <ProductForm initial={edit} onClose={() => setEdit(null)} onDone={() => { setEdit(null); reload(); }} />}
    </>
  );
}
