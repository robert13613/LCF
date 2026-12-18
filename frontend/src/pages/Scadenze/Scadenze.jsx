import { useState, useEffect } from 'react';
import { getScadenze, getTrasferimenti, aggiornaTrasferimento, FALLBACK_BANNER } from '../../services/adminApi.js';
import { getAnagrafiche, nomePunto } from '../../services/anagraficheApi.js';
import './Scadenze.css';

// Il backend accetta solo un lunedì: qualunque giorno scelto diventa il lunedì della sua settimana.
function lunediDi(iso) {
  const d = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(d.getTime())) return '';
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

export default function Scadenze() {
  const [punto, setPunto] = useState('PR01');
  const [punti, setPunti] = useState([]);
  const [erroreAzione, setErroreAzione] = useState('');
  const [settimana, setSettimana] = useState('');
  const [dati, setDati] = useState(null);
  const [datiTrasferimenti, setDatiTrasferimenti] = useState(null);
  const [fallback, setFallback] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getAnagrafiche().then((a) => setPunti(a.punti)).catch(() => {});
  }, []);

  useEffect(() => {
    let annullato = false;

    async function caricaDati() {
      setLoading(true);
      const [s, t] = await Promise.all([
        getScadenze(punto, settimana),
        getTrasferimenti(punto, settimana),
      ]);

      if (!annullato) {
        setDati(s.data);
        setDatiTrasferimenti(t.data);
        setFallback(s.fallback || t.fallback);
        setLoading(false);
      }
    }

    caricaDati();
    return () => {
      annullato = true;
    };
  }, [punto, settimana]);

  if (loading) {
    return (
      <div className="scadenze-page">
        <div className="scadenze-card">
          <p>Caricamento dati...</p>
        </div>
      </div>
    );
  }

  const previsione = dati?.previsione_arrivi || {};
  const fmt = (n, dec = 0) => (n == null ? '—' : Number(n).toLocaleString('it-IT', { maximumFractionDigits: dec }));

  async function cambiaStato(t, stato) {
    setErroreAzione('');
    try {
      const agg = await aggiornaTrasferimento(t.id, stato);
      setDatiTrasferimenti((d) => ({
        ...d,
        trasferimenti: d.trasferimenti.map((x) => (x.id === t.id ? { ...x, stato: agg.stato ?? stato } : x)),
      }));
    } catch (e) {
      setErroreAzione(e.message || 'Operazione non riuscita');
    }
  }
  const righe = dati?.righe || [];
  const totali = dati?.totali || {};
  const trasferimenti = datiTrasferimenti?.trasferimenti || [];

  const getUrgencyColor = (urgenza) => {
    switch (urgenza) {
      case 'scaduta': return '#c62828';
      case 'alta': return '#ef6c00';
      case 'media': return '#f9a825';
      case 'bassa': return '#2e7d32';
      default: return '#9e9e9e';
    }
  };

  return (
    <div className="scadenze-page">
      {fallback && (
        <div className="fallback-banner">{FALLBACK_BANNER}</div>
      )}

      <div className="scadenze-toolbar">
        <label className="toolbar-label" htmlFor="scadenze-punto">Punto di distribuzione</label>
        <select
          id="scadenze-punto"
          className="toolbar-select"
          value={punto}
          onChange={(e) => setPunto(e.target.value)}
        >
          {(punti.length ? punti : [{ id: punto, nome: punto }]).map((p) => (
            <option key={p.id} value={p.id}>{nomePunto(punti, p.id)}</option>
          ))}
        </select>
        <label className="toolbar-label" htmlFor="scadenze-settimana">Settimana (lunedì)</label>
        <input
          id="scadenze-settimana"
          className="toolbar-input"
          type="date"
          value={settimana}
          onChange={(e) => setSettimana(e.target.value ? lunediDi(e.target.value) : '')}
        />
      </div>

      <section className="scadenze-section">
        <h2 className="section-title">
          Arrivi previsti della settimana — {nomePunto(punti, dati?.punto_id || punto)}
        </h2>
        <div className="arrivi-grid">
          <div className="arrivi-card">
            <div className="arrivi-label">Kg donati previsti</div>
            <div className="arrivi-value">{fmt(previsione.kg_previsti)} kg</div>
            {previsione.intervallo_basso != null && (
              <div className="arrivi-range">Forbice: tra {fmt(previsione.intervallo_basso)} e {fmt(previsione.intervallo_alto)} kg</div>
            )}
          </div>
          <div className="arrivi-card">
            <div className="arrivi-label">Quota equa</div>
            <div className="arrivi-value">{fmt(previsione.quota_equa_kg)} kg</div>
            {previsione.persone_servite != null && (
              <div className="arrivi-range">per {fmt(previsione.persone_servite)} persone servite</div>
            )}
          </div>
          <div className="arrivi-card">
            <div className="arrivi-label">Copertura</div>
            <div className="arrivi-value">{fmt(previsione.copertura, 2)}</div>
            <div className="arrivi-range">arrivi previsti / quota equa</div>
          </div>
          <div className="arrivi-card">
            <div className="arrivi-label">Modello</div>
            <div className="arrivi-value">{previsione.modello ?? '—'}</div>
          </div>
          <div className="arrivi-card">
            <div className="arrivi-label">Settimana</div>
            <div className="arrivi-value">{dati?.settimana ?? '—'}</div>
          </div>
        </div>
      </section>

      <section className="scadenze-section">
        <h2 className="section-title">Giacenze per categoria (FEFO)</h2>
        <div className="arrivi-grid">
          <div className="arrivi-card">
            <div className="arrivi-label">Kg totali in giacenza</div>
            <div className="arrivi-value">{totali.kg_in_giacenza ?? 0} kg</div>
          </div>
          <div className="arrivi-card">
            <div className="arrivi-label">Kg in urgenza alta</div>
            <div className="arrivi-value">{totali.kg_urgenza_alta ?? 0} kg</div>
          </div>
          <div className="arrivi-card">
            <div className="arrivi-label">Kg scaduti</div>
            <div className="arrivi-value">{totali.kg_scaduti ?? 0} kg</div>
          </div>
        </div>

        <div className="trasferimenti-list">
          {righe.map((riga) => (
            <div key={`${riga.categoria_id}-${riga.scadenza_piu_vicina ?? 'none'}`} className="trasferimento-card">
              <div className="trasferimento-dettaglio">
                <strong>{riga.categoria}</strong> – {riga.kg} kg
              </div>
              <div className="trasferimento-motivo">
                Scadenza: {riga.scadenza_piu_vicina ?? 'non disponibile'}
                {riga.giorni_alla_scadenza != null ? ` (${riga.giorni_alla_scadenza} gg)` : ''} ·
                Urgenza:{' '}
                <span style={{ color: getUrgencyColor(riga.urgenza) }}>{riga.urgenza}</span>
                {riga.richiede_frigo ? ' · richiede frigorifero' : ''}
              </div>
            </div>
          ))}
          {righe.length === 0 && (
            <p className="empty-row">Nessuna giacenza registrata per punto/settimana.</p>
          )}
        </div>
      </section>

      <section className="scadenze-section">
        <h2 className="section-title">Trasferimenti Salva-scadenze</h2>
        <div className="trasferimenti-list">
          {trasferimenti.map((t) => (
            <div key={t.id} className="trasferimento-card">
              <div className="trasferimento-route">
                <span className="da">{nomePunto(punti, t.da_punto_id)}</span>
                <span className="freccia">→</span>
                <span className="a">{nomePunto(punti, t.a_punto_id)}</span>
              </div>
              <div className="trasferimento-dettaglio">
                <strong>{t.categoria}</strong> – {t.kg} kg
                <br />
                Scadenza: {t.scadenza_piu_vicina ?? 'non disponibile'}
              </div>
              {t.messaggio_volontari && (
                <div className="trasferimento-motivo">{t.messaggio_volontari}</div>
              )}
              <div className="trasferimento-motivo">{t.motivo}</div>
              {t.stato === 'suggerito' && (
                <div className="trasferimento-azioni">
                  <button className="btn-conferma" onClick={() => cambiaStato(t, 'avvisato')}>Organizza</button>
                  <button className="btn-conferma btn-secondario-tr" onClick={() => cambiaStato(t, 'ignorato')}>Ignora</button>
                </div>
              )}
              {t.stato === 'avvisato' && (
                <div className="trasferimento-azioni">
                  <span className="stato-tr">Volontari avvisati</span>
                  <button className="btn-conferma" onClick={() => cambiaStato(t, 'fatto')}>Segna fatto</button>
                </div>
              )}
              {t.stato === 'fatto' && <span className="stato-tr">Trasferimento fatto</span>}
              {t.stato === 'ignorato' && <span className="stato-tr">Ignorato</span>}
            </div>
          ))}
          {erroreAzione && <p className="empty-row">{erroreAzione}</p>}
          {trasferimenti.length === 0 && (
            <p className="empty-row">Nessun trasferimento suggerito per questo punto/settimana.</p>
          )}
        </div>
      </section>
    </div>
  );
}