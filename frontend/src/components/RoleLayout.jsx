import { NavLink, Outlet } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import './RoleLayout.css';

export default function RoleLayout({ children }) {
  const { user, ruolo, logout } = useAuth();
  const ruoloAttivo = String(ruolo || user?.ruolo || '').trim().toLowerCase();
  const etichettaRuolo = ruoloAttivo
    ? `${ruoloAttivo.charAt(0).toUpperCase()}${ruoloAttivo.slice(1)}`
    : 'Utente';
  const identificativoUtente = user?.email || user?.soggetto_id || user?.id || 'Utente';
  const vociMenuPerRuolo = {
    volontario: [{ to: '/miei-turni', label: 'I miei turni' }],
    admin: [
      { to: '/turni', label: 'Turni' },
      { to: '/donazioni', label: 'Donazioni' },
      { to: '/scadenze', label: 'Scadenze' },
      { to: '/impatto', label: 'Impatto' },
    ],
    operatore: [
      { to: '/turni', label: 'Turni' },
      { to: '/donazioni', label: 'Donazioni' },
      { to: '/scadenze', label: 'Scadenze' },
      { to: '/impatto', label: 'Impatto' },
    ],
    donatore: [
      { to: '/nuova-donazione', label: 'Nuova donazione' },
      { to: '/le-mie-donazioni', label: 'Le mie donazioni' },
      { to: '/impatto', label: 'Impatto' },
    ],
  };
  const vociMenu = vociMenuPerRuolo[ruoloAttivo] || [];

  return (
    <div className="role-layout">
      <header className="role-header">
        <div className="header-brand">
          <span className="logo">Buby Solidale</span>
          <span className="role-badge">{etichettaRuolo}</span>
        </div>

        <nav className="header-menu">
          {vociMenu.map((voce) => (
            <NavLink
              key={voce.to}
              to={voce.to}
              end
              className={({ isActive }) => `menu-link${isActive ? ' active' : ''}`}
            >
              {voce.label}
            </NavLink>
          ))}
        </nav>

        <div className="header-user">
          <span className="user-info">{identificativoUtente}</span>
          <button className="btn-logout" onClick={logout}>Esci</button>
        </div>
      </header>

      <main className="role-content">
        {children || <Outlet />}
      </main>
    </div>
  );
}