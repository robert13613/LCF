import { Outlet, Link } from 'react-router-dom';
import './App.css';

function App() {
  return (
    <div className="app-container">
      <header className="navbar">
        <div className="logo">Buby Solidale</div>
        
        {/* Selettore del Punto */}
        <select className="punto-selector">
          <option>Torino Centro</option>
          <option>Torino Barriera</option>
          <option>Moncalieri</option>
        </select>

        {/* Riga Dati Aggiornati */}
        <span className="last-update">Dati aggiornati al 02/12/2026</span>

        {/* Menu di Navigazione */}
        <nav className="menu-links">
          <Link to="/">Scadenze</Link>
          <Link to="/turni">Turni</Link>
          <Link to="/impatto">Impatto</Link>
          <Link to="/messaggi">Messaggi</Link>
          <Link to="/moduli">Moduli</Link>
        </nav>
      </header>

      {/* Qui verrà mostrato il contenuto delle pagine */}
      <main className="page-content">
        <Outlet />
      </main>
    </div>
  );
}

export default App;