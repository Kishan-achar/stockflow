import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

export function useFetch(path, params) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const key = JSON.stringify(params || {});
  const load = useCallback(async () => {
    setState((s) => ({ ...s, loading: true, error: null }));
    try { setState({ data: await api(path, { params: JSON.parse(key) }), error: null, loading: false }); }
    catch (e) { setState({ data: null, error: e, loading: false }); }
  }, [path, key]);
  useEffect(() => { load(); }, [load]);
  return { ...state, reload: load };
}

export function Async({ loading, error, empty, children, onRetry }) {
  if (loading) return <div className="state">Loading…</div>;
  if (error) return <div className="state error">{error.message} {onRetry && <button onClick={onRetry}>Retry</button>}</div>;
  if (empty) return <div className="state">{typeof empty === "string" ? empty : "Nothing here yet."}</div>;
  return children;
}

export function ErrorBox({ error }) {
  if (!error) return null;
  return <div className="alert">{(error.lines || [error.message]).map((l, i) => <div key={i}>{l}</div>)}</div>;
}

export function Pager({ data, page, setPage }) {
  if (!data || data.count <= data.results.length && !data.next && !data.previous) return null;
  return (
    <div className="pager">
      <button disabled={!data.previous} onClick={() => setPage(page - 1)}>← Prev</button>
      <span>Page {page} · {data.count} total</span>
      <button disabled={!data.next} onClick={() => setPage(page + 1)}>Next →</button>
    </div>
  );
}

export const num = (v, d = 2) => (v == null ? "—" : Number(v).toLocaleString(undefined, { maximumFractionDigits: d }));
export const dt = (s) => new Date(s).toLocaleString();

export function Modal({ title, onClose, children }) {
  return (
    <div className="backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="row between"><h3>{title}</h3><button className="ghost" onClick={onClose}>✕</button></div>
        {children}
      </div>
    </div>
  );
}
