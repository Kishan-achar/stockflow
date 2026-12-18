import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Async, ErrorBox, Modal, num, useFetch } from "../hooks";

function WarehouseForm({ initial, onDone, onClose }) {
  const [f, setF] = useState({ name: "", address: "", is_active: true, ...initial });
  const [error, setError] = useState(null);
  async function submit(e) {
    e.preventDefault(); setError(null);
    try {
      await api(f.id ? `/warehouses/${f.id}/` : "/warehouses/", { method: f.id ? "PATCH" : "POST", body: { name: f.name, address: f.address, is_active: f.is_active } });
      onDone();
    } catch (err) { setError(err); }
  }
  return (
    <Modal title={f.id ? "Edit warehouse" : "New warehouse"} onClose={onClose}>
      <form onSubmit={submit}>
        <label>Name<input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
        <label>Address<input value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} /></label>
        <label className="check"><input type="checkbox" checked={f.is_active} onChange={(e) => setF({ ...f, is_active: e.target.checked })} /> Active</label>
        <ErrorBox error={error} /><button className="primary">Save</button>
      </form>
    </Modal>
  );
}

function StockView({ wh, onClose }) {
  const { data, loading, error } = useFetch("/stock-levels/", { warehouse: wh.id, page_size: 200 });
  const rows = data?.results.filter((r) => Number(r.quantity) !== 0);
  return (
    <Modal title={`Stock in ${wh.name}`} onClose={onClose}>
      <Async loading={loading} error={error} empty={rows?.length === 0 && "No stock held here."}>
        <div className="scroll"><table><thead><tr><th>SKU</th><th>Product</th><th>Qty</th></tr></thead>
          <tbody>{rows?.map((r) => <tr key={r.id}><td>{r.product_sku}</td><td>{r.product_name}</td><td>{num(r.quantity, 3)}</td></tr>)}</tbody></table></div>
      </Async>
    </Modal>
  );
}

export default function Warehouses() {
  const { can } = useAuth();
  const { data, loading, error, reload } = useFetch("/warehouses/", { page_size: 100 });
  const [edit, setEdit] = useState(null);
  const [view, setView] = useState(null);
  return (
    <>
      <div className="row between"><h1>Warehouses</h1>{can.writeCatalog && <button className="primary" onClick={() => setEdit({})}>+ New warehouse</button>}</div>
      <Async loading={loading} error={error} onRetry={reload} empty={data?.results.length === 0 && "No warehouses yet. Create one to start receiving stock."}>
        <div className="scroll"><table><thead><tr><th>Name</th><th>Address</th><th>Status</th><th></th></tr></thead>
          <tbody>{data?.results.map((w) => (
            <tr key={w.id}><td>{w.name}</td><td>{w.address}</td><td>{w.is_active ? "Active" : "Inactive"}</td>
              <td className="row"><button className="ghost" onClick={() => setView(w)}>View stock</button>
                {can.writeCatalog && <button className="ghost" onClick={() => setEdit(w)}>Edit</button>}</td></tr>))}</tbody></table></div>
      </Async>
      {edit && <WarehouseForm initial={edit} onClose={() => setEdit(null)} onDone={() => { setEdit(null); reload(); }} />}
      {view && <StockView wh={view} onClose={() => setView(null)} />}
    </>
  );
}
