import { useState, useEffect } from 'react';
import { getTurni, getSostituti, FALLBACK_BANNER } from '../../services/adminApi.js';
import './Turni.css';

const PUNTI = [
  { value: '', label: 'Tutti i punti (rete)' },
  { value: 'PR01', label: 'PR01 - Torino Centro' },
  { value: 'PR02', label: 'PR02 - Porta Palazzo' },
  { value: 'PR03', label: 'PR03 - San Salvario' },
  { value: 'PR04', label: 'PR04 - Barriera di Milano' },
  { value: 'PR07', label: 'PR07 - Aurora' },
];

function formattaData(valore) {
  if (!valore) return 'Data non disponibile';
  const data = new Date(`${valore}T00:00:00`);
  return Number.isNaN(data.getTime())
    ? valore
    : new Intl.DateTimeFormat('it-IT', { weekday: 'long', day: 'numeric', month: 'long' }).format(data);
}

export default function Turni() {
  const [punto, setPunto] = useState('');
  const [settimana, setSettimana] = useState('');
  const [dati, setDati] = useState(null);
  const [fallback, setFallback] = useState(false);
  const [loading, setLoading] = useState(true);
  const [turnoSelezionato, setTurnoSelezionato] = useState(null);
  const [sostituti, setSostituti] = useState(null);
  const [loadingSostituti, setLoadingSostituti] = useState(false);

  useEffect(() => {
    let annullato = false;
    async function caricaTurni() {
      setLoading(true);
      const res = await getTurni(punto, settimana);
      if (!annullato) {
        setDati(res.data);
        setFallback(res.fallback);
        setLoading(false);
      }
    }
    caricaTurni();
    return () => { annullato = true; };
  }, [punto, settimana]);

  const apriSostituti = async (assegnazioneId) => {
    setTurnoSelezionato(assegnazioneId);
    setSostituti(null);
    setLoadingSostituti(true);
    const res = await getSostituti(assegnazioneId);
    setSostituti(res.data);
    setLoadingSostituti(false);
  };

  const chiudiModale = () => {
    setTurnoSelezionato(null);
    setSostituti(null);
  };

  const getTermometroClass = (livello) => {
    if (livello === 'alto') return 'termometro-alto';
    if (livello === 'medio') return 'termometro-medio';
    return 'termometro-basso';
  };

  if (loading) {
    return (
      <div className="turni-container">
        <p>Caricamento turni...</p>
      </div>
    );
  }

  const turni = dati?.turni || [];
  const riepilogo = dati?.riepilogo || {};
  const punti = riepilogo.punti || [];

  return (
    <div className="turni-container">
      {fallback && <div className="fallback-banner">{FALLBACK_BANNER}</div>}

      <div className="turni-toolbar">
        <label className="toolbar-label" htmlFor="turni-punto">Punto di distribuzione</label>
        <select
          id="turni-punto"
          className="toolbar-select"
          value={punto}
          onChange={(e) => setPunto(e.target.value)}
        >
          {PUNTI.map((p) => (
            <option key={p.value} value={p.value}>{p.label}</option>
          ))}
        </select>
        <label className="toolbar-label" htmlFor="turni-settimana">Settimana (lunedì)</label>
        <input
          id="turni-settimana"
          className="toolbar-input"
          type="date"
          value={settimana}
          onChange={(e) => setSettimana(e.target.value)}
        />
      </div>

      <section className="turni-section">
        <h2 className="section-title">Termometro dei punti</h2>
        <div className="termometri-grid">
          {punti.map((p) => (
            <div key={p.punto_id} className={`termometro-card ${getTermometroClass(p.termometro)}`}>
              <strong>{p.punto_id}</strong>
              <span>Copertura: {p.termometro || 'n.d.'}</span>
            </div>
          ))}
          {punti.length === 0 && <p className="empty-row">Nessun punto con stime per questa settimana.</p>}
        </div>
      </section>

      <section className="turni-section">
        <h2 className="section-title">
          Turni della settimana {riepilogo.turni != null ? `(${riepilogo.turni} turni, ${riepilogo.assegnazioni} assegnazioni)` : ''}
        </h2>
        <div className="lista-turni">
          {turni.map((turno) => (
            <div key={turno.turno_id} className={`card-turno ${turno.da_rinforzare ? 'card-rinforzare' : ''}`}>
              <div className="header-turno">
                <div>
                  <strong>{formattaData(turno.data)}</strong> · {turno.ora_inizio}–{turno.ora_fine} ({turno.fascia})
                  <span className="punto-ritiro">📍 {turno.punto_id}</span>
                </div>
                <div className="header-badges">
                  {turno.probabilita_scoperto != null && (
                    <span className="probabilita">
                      Probabilità scoperto: {(turno.probabilita_scoperto * 100).toFixed(0)}%
                    </span>
                  )}
                  {turno.da_rinforzare && (
                    <span className="badge-rinforzo">⚠️ Da rinforzare</span>
                  )}
                </div>
              </div>

              <div className="dettagli-turno">
                <div className="volontari-list">
                  <strong>Volontari assegnati:</strong>
                  {turno.assegnazioni?.length ? (
                    <ul>
                      {turno.assegnazioni.map((a) => (
                        <li key={a.assegnazione_id}>
                          <span className={`stato-${a.stato}`}>{a.stato}</span>{' '}
                          {a.nome || a.volontario_id || 'Volontario'}
                          {a.stato !== 'coperto' && a.stato !== 'sostituito' && (
                            <button
                              className="btn-sostituti"
                              onClick={() => apriSostituti(a.assegnazione_id)}
                            >
                              Vedi sostituti
                            </button>
                          )}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p>Nessun volontario assegnato</p>
                  )}
                </div>
              </div>
            </div>
          ))}
          {turni.length === 0 && (
            <p className="empty-row">Nessun turno per punto/settimana selezionati.</p>
          )}
        </div>
      </section>

      {turnoSelezionato && (
        <div className="modale-sfondo" onClick={chiudiModale}>
          <div className="modale-sostituti" onClick={(e) => e.stopPropagation()}>
            <h3>Sostituti suggeriti per {turnoSelezionato}</h3>
            {loadingSostituti && <p>Caricamento sostituti...</p>}
            {!loadingSostituti && sostituti && (
              <>
                {sostituti.turno && (
                  <p className="modale-turno-info">
                    Turno: {sostituti.turno.punto_id} – {formattaData(sostituti.turno.data)} {sostituti.turno.ora_inizio}–{sostituti.turno.ora_fine}
                  </p>
                )}
                {sostituti.sostituti?.length ? (
                  <ul className="sostituti-list">
                    {sostituti.sostituti.map((s) => (
                      <li key={s.volontario_id} className="sostituto-card">
                        <div className="sostituto-head">
                          <strong>#{s.posizione} {s.nome || s.volontario_id}</strong>
                          <span className="punteggio">{(s.punteggio * 100).toFixed(0)}%</span>
                        </div>
                        <ul className="motivi">
                          {(s.motivi || []).map((m, i) => <li key={i}>{m}</li>)}
                        </ul>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p>Nessun sostituto suggerito per questa assegnazione.</p>
                )}
              </>
            )}
            <button className="btn-chiudi" onClick={chiudiModale}>Chiudi</button>
          </div>
        </div>
      )}
    </div>
  );
}