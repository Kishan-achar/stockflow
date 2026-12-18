import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import Dashboard from "./pages/Dashboard";
import Login from "./pages/Login";
import Movements from "./pages/Movements";
import Products from "./pages/Products";
import Reports from "./pages/Reports";
import Users from "./pages/Users";
import Warehouses from "./pages/Warehouses";

function Layout({ children }) {
  const { user, can, signOut } = useAuth();
  return (
    <div className="shell">
      <aside>
        <h2>📦 StockFlow</h2>
        <div className="muted small">{user.company_name}</div>
        <nav>
          <NavLink to="/" end>Dashboard</NavLink>
          <NavLink to="/products">Products</NavLink>
          <NavLink to="/warehouses">Warehouses</NavLink>
          <NavLink to="/movements">Stock movements</NavLink>
          {can.reports && <NavLink to="/reports">Reports</NavLink>}
          {can.users && <NavLink to="/users">Users</NavLink>}
        </nav>
        <div className="foot small">
          <div>{user.email}</div><span className="badge">{user.role}</span>
          <button className="ghost" onClick={signOut}>Sign out</button>
        </div>
      </aside>
      <main>{children}</main>
    </div>
  );
}

export default function App() {
  const { user, can } = useAuth();
  return (
    <Routes>
      <Route path="/login" element={user ? <Navigate to="/" /> : <Login />} />
      <Route path="/accept-invite" element={user ? <Navigate to="/" /> : <Login invite />} />
      <Route path="*" element={!user ? <Navigate to="/login" /> : (
        <Layout>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/products" element={<Products />} />
            <Route path="/warehouses" element={<Warehouses />} />
            <Route path="/movements" element={<Movements />} />
            <Route path="/reports" element={can.reports ? <Reports /> : <Navigate to="/" />} />
            <Route path="/users" element={can.users ? <Users /> : <Navigate to="/" />} />
            <Route path="*" element={<Navigate to="/" />} />
          </Routes>
        </Layout>
      )} />
    </Routes>
  );
}
