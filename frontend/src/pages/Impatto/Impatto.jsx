import { useEffect, useState } from 'react';
import { getImpatto, FALLBACK_BANNER } from '../../services/adminApi.js';
import './Impatto.css';

const PUNTI = [
  { value: 'Tutti i punti', label: 'Tutti i punti' },
  { value: 'PR01', label: 'PR01 - Torino Centro' },
  { value: 'PR02', label: 'PR02 - Porta Palazzo' },
  { value: 'PR03', label: 'PR03 - San Salvario' },
  { value: 'PR04', label: 'PR04 - Barriera di Milano' },
  { value: 'PR07', label: 'PR07 - Aurora' },
];

export default function Impatto() {
  const [da, setDa] = useState('2025-09');
  const [a, setA] = useState('');
  const [punto, setPunto] = useState('Tutti i punti');
  const [dati, setDati] = useState(null);
  const [fallback, setFallback] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let annullato = false;

    async function caricaDati() {
      setLoading(true);
      const res = await getImpatto(
        da,
        a,
        punto === 'Tutti i punti' ? '' : punto,
      );

      if (!annullato) {
        setDati(res.data);
        setFallback(res.fallback);
        setLoading(false);
      }
    }

    caricaDati();
    return () => {
      annullato = true;
    };
  }, [da, a, punto]);

  if (loading) {
    return (
      <div className="impatto-page">
        <div className="impatto-card">
          <p>Caricamento dati...</p>
        </div>
      </div>
    );
  }

  const totali = dati?.totali || {};
  const mensile = dati?.mensile || [];
  const ipotesi = dati?.ipotesi || {};
  const maxKg = Math.max(...mensile.map((m) => Number(m.kg_recuperati) || 0), 1);

  return (
    <div className="impatto-page">
      {fallback && (
        <div className="fallback-banner">{FALLBACK_BANNER}</div>
      )}

      <div className="impatto-toolbar">
        <label className="toolbar-label" htmlFor="impatto-da">Da (mese)</label>
        <input
          id="impatto-da"
          className="toolbar-input"
          type="month"
          value={da}
          onChange={(e) => setDa(e.target.value)}
        />
        <label className="toolbar-label" htmlFor="impatto-a">A (mese)</label>
        <input
          id="impatto-a"
          className="toolbar-input"
          type="month"
          value={a}
          onChange={(e) => setA(e.target.value)}
        />
        <label className="toolbar-label" htmlFor="impatto-punto">Punto</label>
        <select
          id="impatto-punto"
          className="toolbar-select"
          value={punto}
          onChange={(e) => setPunto(e.target.value)}
        >
          {PUNTI.map((p) => (
            <option key={p.value} value={p.value}>{p.label}</option>
          ))}
        </select>
      </div>

      <section className="impatto-section">
        <h2 className="section-title">Numeri chiave della rete</h2>
        <div className="kpi-grid">
          <div className="kpi-card">
            <div className="kpi-label">Pasti equivalenti</div>
            <div className="kpi-value">{totali.pasti_equivalenti ?? 0}</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Kg cibo recuperato</div>
            <div className="kpi-value">{totali.kg_recuperati ?? 0} kg</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Kg distribuiti stimati</div>
            <div className="kpi-value">{totali.kg_distribuiti_stimati ?? 0} kg</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Kg scartati</div>
            <div className="kpi-value">{totali.kg_scartati ?? 0} kg</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Tasso spreco</div>
            <div className="kpi-value">{((totali.tasso_spreco || 0) * 100).toFixed(1)}%</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Ore volontariato</div>
            <div className="kpi-value">{totali.ore_volontariato ?? 0}</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Tasso scopertura turni</div>
            <div className="kpi-value">{((totali.tasso_scopertura_turni || 0) * 100).toFixed(1)}%</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Nuclei attivi</div>
            <div className="kpi-value">{totali.nuclei_attivi ?? 0}</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Persone raggiunte</div>
            <div className="kpi-value">{totali.persone_raggiunte ?? 0}</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Minori raggiunti</div>
            <div className="kpi-value">{totali.minori_raggiunti ?? 0}</div>
          </div>
        </div>
      </section>

      <section className="impatto-section">
        <h2 className="section-title">Andamento mensile</h2>
        <div className="chart-container">
          <div className="bar-chart">
            {mensile.map((m) => {
              const kg = Number(m.kg_recuperati) || 0;
              const altezzaPx = Math.max(Math.round((kg / maxKg) * 140), kg > 0 ? 8 : 0);
              return (
                <div key={m.mese} className="bar-group">
                  <div className="bar" style={{ height: `${altezzaPx}px` }} />
                  <div className="bar-label">{m.mese}</div>
                  <div className="bar-value">{kg} kg</div>
                </div>
              );
            })}
            {mensile.length === 0 && (
              <p className="empty-row">Nessun dato mensile per i filtri selezionati.</p>
            )}
          </div>
        </div>
      </section>

      <section className="impatto-section">
        <h2 className="section-title">Metodo di calcolo</h2>
        <div className="metrics-grid">
          <div className="metric-card">
            <div className="metric-label">Kg equivalenti per pasto</div>
            <div className="metric-value">{ipotesi.kg_per_pasto ?? 0.5}</div>
          </div>
          {(ipotesi.note || []).map((nota) => (
            <div key={nota} className="metric-card">
              <div className="metric-label">Nota</div>
              <div className="metric-value">{nota}</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
