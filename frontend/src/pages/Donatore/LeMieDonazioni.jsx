import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { getAnagrafiche, nomePunto } from '../../services/anagraficheApi.js';
import { getMieDonazioni } from '../../services/donatoreApi.js';
import './Donatore.css';

const STATI = {
  offerta: 'In attesa di conferma',
  accettata: 'Accettata',
  ritiro_programmato: 'Ritiro programmato',
  ricevuta: 'Ricevuta',
  rifiutata: 'Non accettata',
  annullata: 'Annullata',
};

function formattaData(iso) {
  const d = new Date(`${iso}T00:00:00`);
  return Number.isNaN(d.getTime())
    ? iso
    : new Intl.DateTimeFormat('it-IT', { day: 'numeric', month: 'long', year: 'numeric' }).format(d);
}

export default function LeMieDonazioni() {
  const [donazioni, setDonazioni] = useState(null);
  const [punti, setPunti] = useState([]);
  const [stato, setStato] = useState('');
  const [errore, setErrore] = useState('');

  useEffect(() => {
    getAnagrafiche().then((a) => setPunti(a.punti)).catch(() => {});
  }, []);

  useEffect(() => {
    let annullato = false;
    setErrore('');
    getMieDonazioni(stato)
      .then((r) => !annullato && setDonazioni(r.donazioni))
      .catch((e) => !annullato && setErrore(e.message));
    return () => {
      annullato = true;
    };
  }, [stato]);

  const kgTotali = (donazioni || [])
    .filter((d) => ['accettata', 'ritiro_programmato', 'ricevuta'].includes(d.stato_corrente))
    .reduce((s, d) => s + d.kg_totali, 0);

  return (
    <div className="donatore-page">
      <section className="donatore-card donatore-intestazione">
        <div>
          <p className="sovratitolo">Donatore</p>
          <h1>Le mie donazioni</h1>
          {donazioni && donazioni.length > 0 && (
            <p className="donatore-sottotitolo">
              {donazioni.length === 1 ? '1 donazione' : `${donazioni.length} donazioni`} dall’app · <strong>{Math.round(kgTotali * 10) / 10} kg</strong> accettati o
              ricevuti
            </p>
          )}
        </div>
        <div className="donatore-azioni">
          <label className="filtro">
            <span>Stato</span>
            <select value={stato} onChange={(e) => setStato(e.target.value)}>
              <option value="">Tutti</option>
              {Object.entries(STATI).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <Link className="btn-primario" to="/nuova-donazione">+ Nuova donazione</Link>
        </div>
      </section>

      {errore && <p className="donatore-errore">{errore}</p>}
      {!donazioni && !errore && <p className="donatore-vuoto">Carico le donazioni…</p>}
      {donazioni && donazioni.length === 0 && (
        <section className="donatore-card">
          <p className="donatore-vuoto">
            Nessuna donazione {stato ? 'in questo stato' : 'ancora'}.{' '}
            <Link to="/nuova-donazione">Inserisci la prima</Link>.
          </p>
        </section>
      )}

      <div className="donazioni-griglia">
        {(donazioni || []).map((d) => (
          <article key={d.id} className="donatore-card donazione">
            <header className="donazione-testa">
              <div>
                <h3>{formattaData(d.data)}</h3>
                <p className="donazione-meta">{d.id} · {nomePunto(punti, d.punto_id)}</p>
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
                    {r.unita === 'pz' && <small> ≈ {r.kg} kg</small>}
                  </span>
                </li>
              ))}
            </ul>
            <p className="donazione-totale">Totale {d.kg_totali} kg</p>
          </article>
        ))}
      </div>
    </div>
  );
}
