import { useAuth } from '../../context/AuthContext.jsx';
import './Home.css';

export default function Home() {
  const { user, ruolo, logout, loading, error } = useAuth();

  while (loading) {
    return (
      <div className="home-page">
        <div className="home-card">
          <p>Caricamento...</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="home-page">
        <div className="home-card">
          <p className="error">{error}</p>
          <button className="btn-logout" onClick={logout}>
            Torna al login
          </button>
        </div>
      </div>
    );
  }

  const email = user?.email || 'non disponibile';
  const nome = user?.nome || '';
  const cognome = user?.cognome || '';
  const nomeCompleto = (nome || cognome)
    ? `${nome} ${cognome}`.trim()
    : email;

  return (
    <div className="home-page">
      <div className="home-card">
        <h1 className="home-title">Accesso effettuato</h1>
        <p className="home-welcome">Benvenuto/a, <strong>{nomeCompleto}</strong>.</p>
        <p className="home-email">Email: {email}</p>
        <p className="home-ruolo">Ruolo: <strong>{ruolo || 'non definito'}</strong></p>
        <button className="btn-logout" onClick={logout}>
          Esci
        </button>
      </div>
    </div>
  );
}