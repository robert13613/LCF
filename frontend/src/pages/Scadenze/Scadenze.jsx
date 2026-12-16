import { useState, useEffect } from 'react';
import { getScadenze, getTrasferimenti, FALLBACK_BANNER } from '../../services/adminApi.js';
import './Scadenze.css';

const PUNTI = [
  { value: 'tutti', label: 'Tutti i punti (rete)' },
  { value: 'PR01', label: 'PR01 - Torino Centro' },
  { value: 'PR02', label: 'PR02 - Porta Palazzo' },
  { value: 'PR03', label: 'PR03 - San Salvario' },
  { value: 'PR04', label: 'PR04 - Barriera di Milano' },
  { value: 'PR07', label: 'PR07 - Aurora' },
];

export default function Scadenze() {
  const [punto, setPunto] = useState('PR03');
  const [settimana, setSettimana] = useState('');
  const [dati, setDati] = useState(null);
  const [datiTrasferimenti, setDatiTrasferimenti] = useState(null);
  const [fallback, setFallback] = useState(false);
  const [loading, setLoading] = useState(true);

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

  const previsione = dati?.previsione_settimana_successiva || {};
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
          {PUNTI.map((p) => (
            <option key={p.value} value={p.value}>{p.label}</option>
          ))}
        </select>
        <label className="toolbar-label" htmlFor="scadenze-settimana">Settimana (lunedì)</label>
        <input
          id="scadenze-settimana"
          className="toolbar-input"
          type="date"
          value={settimana}
          onChange={(e) => setSettimana(e.target.value)}
        />
      </div>

      <section className="scadenze-section">
        <h2 className="section-title">
          Arrivi previsti della settimana successiva{dati?.punto_nome ? ` — ${dati.punto_nome}` : ''}
        </h2>
        <div className="arrivi-grid">
          <div className="arrivi-card">
            <div className="arrivi-label">Kg donati previsti</div>
            <div className="arrivi-value">{previsione.donato_kg ?? '—'} kg</div>
            {previsione.forbice_donato && (
              <div className="arrivi-range">Forbice: {previsione.forbice_donato}</div>
            )}
          </div>
          <div className="arrivi-card">
            <div className="arrivi-label">Kg distribuiti previsti</div>
            <div className="arrivi-value">{previsione.distribuito_kg ?? '—'} kg</div>
          </div>
          <div className="arrivi-card">
            <div className="arrivi-label">Copertura stimata</div>
            <div className="arrivi-value">
              {previsione.copertura_giorni != null ? `${previsione.copertura_giorni} gg` : '—'}
              {previsione.copertura_pct != null && (
                <span className="copertura-ratio">({previsione.copertura_pct}%)</span>
              )}
            </div>
          </div>
          <div className="arrivi-card">
            <div className="arrivi-label">Modello</div>
            <div className="arrivi-value">{previsione.modello ?? '—'}</div>
          </div>
          <div className="arrivi-card">
            <div className="arrivi-label">Settimana rilevata</div>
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
                <span className="da">{t.da_punto_id}</span>
                <span className="freccia">→</span>
                <span className="a">{t.a_punto_id}</span>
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
              <button
                className="btn-conferma"
                onClick={() => {
                  const nuovaLista = trasferimenti.map((item) =>
                    item.id === t.id ? { ...item, stato: 'confermato' } : item
                  );
                  setDatiTrasferimenti({ ...datiTrasferimenti, trasferimenti: nuovaLista });
                }}
              >
                {t.stato === 'confermato' ? 'Confermato' : 'Conferma trasferimento'}
              </button>
            </div>
          ))}
          {trasferimenti.length === 0 && (
            <p className="empty-row">Nessun trasferimento suggerito per questo punto/settimana.</p>
          )}
        </div>
      </section>
    </div>
  );
}