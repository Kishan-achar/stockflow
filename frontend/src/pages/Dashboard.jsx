import { Async, dt, num, useFetch } from "../hooks";

export default function Dashboard() {
  const { data, loading, error, reload } = useFetch("/dashboard/");
  return (
    <>
      <h1>Dashboard</h1>
      <Async loading={loading} error={error} onRetry={reload}>
        {data && (
          <>
            <div className="cards">
              <div className="card stat"><span>Total SKUs</span><b>{data.total_skus}</b></div>
              <div className="card stat"><span>Stock value</span><b>{data.total_stock_value == null ? "Restricted" : num(data.total_stock_value)}</b></div>
              <div className={`card stat ${data.low_stock_count ? "warn" : ""}`}><span>Low-stock products</span><b>{data.low_stock_count}</b></div>
            </div>
            <h3>Recent movements</h3>
            <Async empty={data.recent_movements.length === 0 && "No movements recorded yet."}>
              <div className="scroll"><table>
                <thead><tr><th>When</th><th>Type</th><th>Product</th><th>Qty</th><th>From → To</th><th>By</th></tr></thead>
                <tbody>{data.recent_movements.map((m) => (
                  <tr key={m.id}><td>{dt(m.created_at)}</td><td><span className="badge">{m.type}</span></td><td>{m.product_sku}</td>
                    <td>{num(m.quantity, 3)}</td><td>{m.from_warehouse_name || "—"} → {m.to_warehouse_name || "—"}</td><td>{m.created_by_email}</td></tr>
                ))}</tbody>
              </table></div>
            </Async>
          </>
        )}
      </Async>
    </>
  );
}
