import { useEffect, useMemo, useState } from 'react';
import { getAnagrafiche, nomePunto } from '../../services/anagraficheApi.js';
import { getRinforzi, getSostituti, getTurni, registraSostituzione } from '../../services/operatoreApi.js';
import './Turni.css';

const ETICHETTA_STATO = {
  pianificato: 'Pianificato',
  coperto: 'Coperto',
  parziale: 'Parziale',
  scoperto: 'Scoperto',
  sostituito: 'Sostituito',
};

const ETICHETTA_TERMOMETRO = { basso: 'Tranquillo', medio: 'Da tenere d’occhio', alto: 'A rischio' };

// Le assegnazioni per cui ha senso cercare un sostituto.
const SOSTITUIBILI = ['pianificato', 'parziale', 'scoperto'];

function percento(p) {
  return p == null ? '–' : `${Math.round(p * 100)}%`;
}

function formattaGiorno(iso) {
  const d = new Date(`${iso}T00:00:00`);
  return Number.isNaN(d.getTime())
    ? iso
    : new Intl.DateTimeFormat('it-IT', { weekday: 'long', day: 'numeric', month: 'long' }).format(d);
}

function lunediDi(iso) {
  const d = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const gg = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${mm}-${gg}`;
}

function Candidati({ titolo, candidati, azione }) {
  if (!candidati.length) {
    return <p className="turni-vuoto">Nessun volontario libero in questa fascia.</p>;
  }
  return (
    <div className="candidati">
      <p className="candidati-titolo">{titolo}</p>
      <ol className="candidati-lista">
        {candidati.map((c) => (
          <li key={c.volontario_id} className="candidato">
            <div className="candidato-testa">
              <strong>{c.nome || c.volontario_id}</strong>
              <span className="candidato-punteggio">affinità {percento(c.punteggio)}</span>
              {azione && azione(c)}
            </div>
            <div className="candidato-motivi">
              {c.motivi.map((m) => <span key={m} className="motivo">{m}</span>)}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}

function Assegnazione({ a, onSostituito }) {
  const [aperto, setAperto] = useState(false);
  const [sostituti, setSostituti] = useState(null);
  const [errore, setErrore] = useState('');
  const [invio, setInvio] = useState(false);

  async function apri() {
    setAperto((v) => !v);
    if (sostituti || aperto) return;
    try {
      const r = await getSostituti(a.assegnazione_id);
      setSostituti(r.sostituti);
    } catch (e) {
      setErrore(e.message);
    }
  }

  async function sostituisci(volontarioId) {
    setInvio(true);
    setErrore('');
    try {
      const r = await registraSostituzione(a.assegnazione_id, volontarioId);
      onSostituito(r);
      setAperto(false);
    } catch (e) {
      setErrore(e.message);
    } finally {
      setInvio(false);
    }
  }

  return (
    <li className="assegnazione">
      <div className="assegnazione-riga">
        <span className="assegnazione-chi">{a.nome || a.volontario_id}</span>
        <span className={`stato-badge stato-${a.stato}`}>
          {ETICHETTA_STATO[a.stato] || a.stato}
          {a.sostituto_id ? ` da ${a.sostituto_id}` : ''}
        </span>
        {SOSTITUIBILI.includes(a.stato) && (
          <button type="button" className="btn-link" onClick={apri}>
            {aperto ? 'Chiudi' : 'Trova sostituto'}
          </button>
        )}
      </div>
      {aperto && (
        <div className="pannello">
          {errore && <p className="turni-errore">{errore}</p>}
          {!sostituti && !errore && <p className="turni-vuoto">Cerco i sostituti…</p>}
          {sostituti && (
            <Candidati
              titolo={`Chi può sostituire ${a.volontario_id}`}
              candidati={sostituti}
              azione={(c) => (
                <button
                  type="button"
                  className="btn-primario"
                  disabled={invio}
                  onClick={() => sostituisci(c.volontario_id)}
                >
                  Sostituisci
                </button>
              )}
            />
          )}
        </div>
      )}
    </li>
  );
}

function TurnoCard({ turno, punti, onSostituito }) {
  const [rinforzi, setRinforzi] = useState(null);
  const [aperto, setAperto] = useState(false);
  const [errore, setErrore] = useState('');

  async function chiAttivare() {
    setAperto((v) => !v);
    if (rinforzi || aperto) return;
    try {
      const r = await getRinforzi(turno.turno_id);
      setRinforzi(r.rinforzi);
    } catch (e) {
      setErrore(e.message);
    }
  }

  const rischio = turno.probabilita_scoperto;

  return (
    <article className={`turno-card${turno.da_rinforzare ? ' da-rinforzare' : ''}`}>
      <header className="turno-testa">
        <div>
          <h3>{nomePunto(punti, turno.punto_id)}</h3>
          <p className="turno-orario">
            {turno.fascia} · {turno.ora_inizio}–{turno.ora_fine}
          </p>
        </div>
        <div className="turno-rischio">
          {turno.da_rinforzare && <span className="badge-rinforzo">Da rinforzare</span>}
          <span className="rischio-valore">rischio {percento(rischio)}</span>
          <span className="rischio-barra" aria-hidden="true">
            <span style={{ width: `${Math.round((rischio || 0) * 100)}%` }} />
          </span>
        </div>
      </header>

      <ul className="assegnazioni">
        {turno.assegnazioni.map((a) => (
          <Assegnazione
            key={a.assegnazione_id}
            a={a}
            onSostituito={(nuova) => onSostituito(turno.turno_id, nuova)}
          />
        ))}
      </ul>

      {turno.da_rinforzare && (
        <div className="turno-azioni">
          <button type="button" className="btn-secondario" onClick={chiAttivare}>
            {aperto ? 'Chiudi' : 'Chi attivare'}
          </button>
        </div>
      )}
      {aperto && (
        <div className="pannello">
          {errore && <p className="turni-errore">{errore}</p>}
          {!rinforzi && !errore && <p className="turni-vuoto">Cerco chi è libero…</p>}
          {rinforzi && <Candidati titolo="Volontari liberi da contattare, in ordine" candidati={rinforzi} />}
        </div>
      )}
    </article>
  );
}

export default function Turni() {
  const [settimana, setSettimana] = useState('');
  const [punto, setPunto] = useState('');
  const [soloRischio, setSoloRischio] = useState(true);
  const [dati, setDati] = useState(null);
  const [punti, setPunti] = useState([]);
  const [errore, setErrore] = useState('');
  const [caricamento, setCaricamento] = useState(true);

  useEffect(() => {
    getAnagrafiche().then((a) => setPunti(a.punti)).catch(() => {});
  }, []);

  useEffect(() => {
    let annullato = false;
    setCaricamento(true);
    setErrore('');
    getTurni(settimana)
      .then((r) => {
        if (annullato) return;
        setDati(r);
        if (!settimana) setSettimana(r.settimana);
      })
      .catch((e) => !annullato && setErrore(e.message))
      .finally(() => !annullato && setCaricamento(false));
    return () => {
      annullato = true;
    };
  }, [settimana]);

  function aggiornaAssegnazione(turnoId, nuova) {
    setDati((d) => ({
      ...d,
      turni: d.turni.map((t) => (t.turno_id !== turnoId ? t : {
        ...t,
        assegnazioni: t.assegnazioni.map((a) => (a.assegnazione_id === nuova.assegnazione_id ? { ...a, ...nuova } : a)),
      })),
    }));
  }

  const turniVisibili = useMemo(() => {
    if (!dati) return [];
    return dati.turni.filter((t) => (!punto || t.punto_id === punto) && (!soloRischio || t.da_rinforzare));
  }, [dati, punto, soloRischio]);

  const perGiorno = useMemo(() => {
    const m = new Map();
    for (const t of turniVisibili) {
      if (!m.has(t.data)) m.set(t.data, []);
      m.get(t.data).push(t);
    }
    return [...m.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [turniVisibili]);

  const nDaRinforzare = dati ? dati.turni.filter((t) => t.da_rinforzare).length : 0;

  return (
    <div className="turni-page">
      <section className="turni-intestazione">
        <div>
          <p className="sovratitolo">Operatore</p>
          <h1>Turni della settimana</h1>
          <p className="turni-sottotitolo">
            Il modello stima per ogni turno la probabilità che resti scoperto. Parti dai turni da rinforzare.
          </p>
        </div>
        <div className="turni-filtri">
          <label>
            <span>Settimana (lunedì)</span>
            <input
              type="date"
              value={settimana}
              onChange={(e) => e.target.value && setSettimana(lunediDi(e.target.value))}
            />
          </label>
          <label>
            <span>Punto</span>
            <select value={punto} onChange={(e) => setPunto(e.target.value)}>
              <option value="">Tutti i punti</option>
              {punti.map((p) => <option key={p.id} value={p.id}>{p.nome} ({p.id})</option>)}
            </select>
          </label>
          <label className="turni-check">
            <input type="checkbox" checked={soloRischio} onChange={(e) => setSoloRischio(e.target.checked)} />
            <span>Solo turni da rinforzare</span>
          </label>
        </div>
      </section>

      {errore && <p className="turni-errore">{errore}</p>}
      {caricamento && !dati && <p className="turni-vuoto">Carico i turni…</p>}

      {dati && (
        <>
          <section className="termometro">
            <h2>Termometro dei punti</h2>
            <div className="termometro-punti">
              {dati.riepilogo.punti.map((p) => (
                <button
                  type="button"
                  key={p.punto_id}
                  className={`termometro-punto livello-${p.termometro || 'nd'}${punto === p.punto_id ? ' selezionato' : ''}`}
                  onClick={() => setPunto(punto === p.punto_id ? '' : p.punto_id)}
                  title="Clicca per vedere solo questo punto"
                >
                  <span className="termometro-nome">{nomePunto(punti, p.punto_id)}</span>
                  <span className="termometro-livello">{ETICHETTA_TERMOMETRO[p.termometro] || 'Nessuna stima'}</span>
                  <span className="termometro-prob">rischio medio {percento(p.probabilita_media)}</span>
                </button>
              ))}
            </div>
            <p className="turni-kpi">
              <strong>{dati.riepilogo.turni}</strong> turni · <strong>{dati.riepilogo.assegnazioni}</strong> assegnazioni ·{' '}
              <strong>{nDaRinforzare}</strong> da rinforzare
            </p>
          </section>

          {perGiorno.length === 0 && (
            <p className="turni-vuoto">Nessun turno da mostrare con questi filtri.</p>
          )}
          {perGiorno.map(([giorno, turni]) => (
            <section key={giorno} className="turni-giorno">
              <h2>{formattaGiorno(giorno)}</h2>
              <div className="turni-griglia">
                {turni.map((t) => (
                  <TurnoCard key={t.turno_id} turno={t} punti={punti} onSostituito={aggiornaAssegnazione} />
                ))}
              </div>
            </section>
          ))}
        </>
      )}
    </div>
  );
}
