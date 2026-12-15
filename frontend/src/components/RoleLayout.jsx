import { NavLink, Outlet } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import './RoleLayout.css';

export default function RoleLayout({ children }) {
  const { user, ruolo, logout } = useAuth();

  const nomeUtente = user?.nome || user?.cognome || user?.email || 'Utente';

  return (
    <div className="role-layout">
      <header className="role-header">
        <div className="header-brand">
          <span className="logo">Buby Solidale</span>
          <span className="role-badge">{ruolo ? ruolo.charAt(0).toUpperCase() + ruolo.slice(1) : 'Admin'}</span>
        </div>

        <nav className="header-menu">
          <NavLink
            to="/scadenze"
            end
            className={({ isActive }) => `menu-link${isActive ? ' active' : ''}`}
          >
            Scadenze
          </NavLink>
          <NavLink
            to="/impatto"
            end
            className={({ isActive }) => `menu-link${isActive ? ' active' : ''}`}
          >
            Impatto
          </NavLink>
        </nav>

        <div className="header-user">
          <span className="user-info">{nomeUtente} ({ruolo || 'admin'})</span>
          <button className="btn-logout" onClick={logout}>Esci</button>
        </div>
      </header>

      <main className="role-content">
        {children || <Outlet />}
      </main>
    </div>
  );
}