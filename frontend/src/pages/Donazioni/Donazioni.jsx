import { useEffect, useState } from 'react';
import { getAnagrafiche, nomePunto } from '../../services/anagraficheApi.js';
import { aggiornaStatoDonazione, getDonazioni } from '../../services/operatoreApi.js';
import '../Donatore/Donatore.css';
import './Donazioni.css';

const STATI = {
  offerta: 'Da gestire',
  accettata: 'Accettata',
  ritiro_programmato: 'Ritiro programmato',
  ricevuta: 'Ricevuta',
  rifiutata: 'Rifiutata',
  annullata: 'Annullata',
};

const FILTRI = [
  { value: 'offerta', label: 'Da gestire' },
  { value: 'accettata', label: 'Accettate' },
  { value: 'ritiro_programmato', label: 'Ritiri programmati' },
  { value: 'ricevuta', label: 'Ricevute' },
  { value: '', label: 'Tutte' },
];

// Passaggi ammessi dal contratto (PATCH /api/donazioni/{id}).
const AZIONI = {
  offerta: [
    { stato: 'accettata', label: 'Accetta', tipo: 'primario' },
    { stato: 'rifiutata', label: 'Rifiuta', tipo: 'secondario' },
  ],
  accettata: [
    { stato: 'ricevuta', label: 'Segna ricevuta', tipo: 'primario' },
    { stato: 'ritiro_programmato', label: 'Programma ritiro', tipo: 'secondario' },
    { stato: 'annullata', label: 'Annulla', tipo: 'link' },
  ],
  ritiro_programmato: [
    { stato: 'ricevuta', label: 'Segna ricevuta', tipo: 'primario' },
    { stato: 'annullata', label: 'Annulla', tipo: 'link' },
  ],
};

function formattaData(iso) {
  const d = new Date(`${iso}T00:00:00`);
  return Number.isNaN(d.getTime())
    ? iso
    : new Intl.DateTimeFormat('it-IT', { weekday: 'short', day: 'numeric', month: 'long' }).format(d);
}

function DonazioneCard({ d, punti, onAggiornata }) {
  const [nota, setNota] = useState('');
  const [invio, setInvio] = useState(false);
  const [errore, setErrore] = useState('');
  const azioni = AZIONI[d.stato_corrente] || [];

  async function cambia(stato) {
    setInvio(true);
    setErrore('');
    try {
      const aggiornata = await aggiornaStatoDonazione(d.id, stato, nota.trim());
      setNota('');
      onAggiornata(aggiornata);
    } catch (e) {
      setErrore(e.message);
    } finally {
      setInvio(false);
    }
  }

  return (
    <article className="donatore-card donazione">
      <header className="donazione-testa">
        <div>
          <h3>{d.donatore_id ? `Donatore ${d.donatore_id}` : 'Donatore occasionale'}</h3>
          <p className="donazione-meta">
            {d.id} · consegna {formattaData(d.data)} · {nomePunto(punti, d.punto_id)}
          </p>
        </div>
        <span className={`stato-donazione stato-${d.stato_corrente}`}>
          {STATI[d.stato_corrente] || d.stato_corrente}
        </span>
      </header>

      <ul className="donazione-righe">
        {d.righe.map((r, i) => (
          <li key={i}>
            <span>{r.prodotto} <small>({r.categoria})</small></span>
            <span>
              {r.quantita} {r.unita === 'pz' ? 'pz' : 'kg'}
              {r.kg_stimato && <small> ≈ {r.kg} kg</small>}
            </span>
          </li>
        ))}
      </ul>
      <p className="donazione-totale">Totale {d.kg_totali} kg</p>

      {azioni.length > 0 && (
        <div className="donazione-gestione">
          <input
            type="text"
            maxLength={500}
            placeholder="Nota (facoltativa), es. ritiro giovedì mattina"
            value={nota}
            onChange={(e) => setNota(e.target.value)}
          />
          <div className="donatore-azioni">
            {azioni.map((a) => (
              <button
                key={a.stato}
                type="button"
                className={a.tipo === 'primario' ? 'btn-primario' : a.tipo === 'secondario' ? 'btn-secondario' : 'btn-link'}
                disabled={invio}
                onClick={() => cambia(a.stato)}
              >
                {a.label}
              </button>
            ))}
          </div>
        </div>
      )}
      {errore && <p className="donatore-errore">{errore}</p>}
    </article>
  );
}

export default function Donazioni() {
  const [stato, setStato] = useState('offerta');
  const [punto, setPunto] = useState('');
  const [donazioni, setDonazioni] = useState(null);
  const [punti, setPunti] = useState([]);
  const [errore, setErrore] = useState('');

  useEffect(() => {
    getAnagrafiche().then((a) => setPunti(a.punti)).catch(() => {});
  }, []);

  useEffect(() => {
    let annullato = false;
    setErrore('');
    setDonazioni(null);
    getDonazioni({ stato, punto })
      .then((r) => !annullato && setDonazioni(r.donazioni))
      .catch((e) => !annullato && setErrore(e.message));
    return () => {
      annullato = true;
    };
  }, [stato, punto]);

  // La card resta visibile col nuovo stato finché non si cambia filtro: l'operatore vede cosa ha fatto.
  function aggiorna(nuova) {
    setDonazioni((ds) => ds.map((d) => (d.id === nuova.id ? nuova : d)));
  }

  const kg = (donazioni || []).reduce((s, d) => s + d.kg_totali, 0);

  return (
    <div className="donatore-page">
      <section className="donatore-card donatore-intestazione">
        <div>
          <p className="sovratitolo">Operatore</p>
          <h1>Donazioni dall’app</h1>
          <p className="donatore-sottotitolo">
            Le offerte dei donatori arrivano qui: accettale e segnale ricevute quando entrano in magazzino.
          </p>
        </div>
        <label className="filtro">
          <span>Punto</span>
          <select value={punto} onChange={(e) => setPunto(e.target.value)}>
            <option value="">Tutti i punti</option>
            {punti.map((p) => <option key={p.id} value={p.id}>{p.nome} ({p.id})</option>)}
          </select>
        </label>
      </section>

      <nav className="filtri-stato" aria-label="Filtra per stato">
        {FILTRI.map((f) => (
          <button
            key={f.value || 'tutte'}
            type="button"
            className={stato === f.value ? 'attivo' : ''}
            onClick={() => setStato(f.value)}
          >
            {f.label}
          </button>
        ))}
      </nav>

      {errore && <p className="donatore-errore">{errore}</p>}
      {!donazioni && !errore && <p className="donatore-vuoto">Carico le donazioni…</p>}
      {donazioni && donazioni.length === 0 && (
        <section className="donatore-card">
          <p className="donatore-vuoto">Nessuna donazione in questo stato.</p>
        </section>
      )}
      {donazioni && donazioni.length > 0 && (
        <p className="donatore-sottotitolo">
          {donazioni.length === 1 ? '1 donazione' : `${donazioni.length} donazioni`} · {Math.round(kg * 10) / 10} kg
        </p>
      )}

      <div className="donazioni-griglia">
        {(donazioni || []).map((d) => (
          <DonazioneCard key={d.id} d={d} punti={punti} onAggiornata={aggiorna} />
        ))}
      </div>
    </div>
  );
}
