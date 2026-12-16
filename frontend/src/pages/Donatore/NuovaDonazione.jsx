import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { getAnagrafiche, nomePunto } from '../../services/anagraficheApi.js';
import { inviaDonazione } from '../../services/donatoreApi.js';
import './Donatore.css';

function oggi() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

const rigaVuota = () => ({ categoria_id: '', prodotto: '', quantita: '', unita: 'kg' });

export default function NuovaDonazione() {
  const [anagrafiche, setAnagrafiche] = useState({ punti: [], categorie: [] });
  const [punto, setPunto] = useState('');
  const [data, setData] = useState(oggi());
  const [righe, setRighe] = useState([rigaVuota()]);
  const [nota, setNota] = useState('');
  const [errore, setErrore] = useState('');
  const [invio, setInvio] = useState(false);
  const [fatta, setFatta] = useState(null);

  useEffect(() => {
    getAnagrafiche().then(setAnagrafiche).catch((e) => setErrore(e.message));
  }, []);

  function cambiaRiga(i, campo, valore) {
    setRighe((rr) => rr.map((r, j) => {
      if (j !== i) return r;
      const nuova = { ...r, [campo]: valore };
      if (campo === 'categoria_id') {
        const cat = anagrafiche.categorie.find((c) => String(c.id) === String(valore));
        if (cat) nuova.unita = cat.unita_standard;
      }
      return nuova;
    }));
  }

  async function invia(e) {
    e.preventDefault();
    setErrore('');
    const complete = righe.filter((r) => r.categoria_id && r.prodotto.trim() && Number(r.quantita) > 0);
    if (!punto) return setErrore('Scegli il punto dove porterai la donazione.');
    if (!complete.length) return setErrore('Aggiungi almeno un prodotto con categoria, nome e quantità.');
    setInvio(true);
    try {
      const r = await inviaDonazione({
        punto_id: punto,
        data,
        righe: complete.map((x) => ({
          categoria_id: Number(x.categoria_id),
          prodotto: x.prodotto.trim(),
          quantita: Number(x.quantita),
          unita: x.unita,
        })),
        nota: nota.trim() || undefined,
      });
      setFatta(r);
    } catch (err) {
      setErrore(err.message);
    } finally {
      setInvio(false);
    }
  }

  function nuova() {
    setFatta(null);
    setRighe([rigaVuota()]);
    setNota('');
  }

  if (fatta) {
    return (
      <div className="donatore-page">
        <section className="donatore-card donatore-conferma">
          <p className="sovratitolo">Grazie!</p>
          <h1>Donazione {fatta.id} inviata</h1>
          <p>
            {fatta.kg_totali} kg per {nomePunto(anagrafiche.punti, fatta.punto_id)}. Ora è <strong>in attesa di
            conferma</strong>: l’operatore del punto la accetta e la vedrai cambiare stato in “Le mie donazioni”.
          </p>
          <div className="donatore-azioni">
            <Link className="btn-primario" to="/le-mie-donazioni">Le mie donazioni</Link>
            <button type="button" className="btn-secondario" onClick={nuova}>Un’altra donazione</button>
          </div>
        </section>
      </div>
    );
  }

  return (
    <div className="donatore-page">
      <section className="donatore-card">
        <p className="sovratitolo">Donatore</p>
        <h1>Nuova donazione</h1>
        <p className="donatore-sottotitolo">Dicci cosa vuoi donare: il punto lo riceve e lo mette nelle previsioni.</p>
      </section>

      <form className="donatore-card donatore-form" onSubmit={invia}>
        <div className="campi">
          <label>
            <span>Punto di consegna</span>
            <select value={punto} onChange={(e) => setPunto(e.target.value)} required>
              <option value="">Scegli…</option>
              {anagrafiche.punti.map((p) => <option key={p.id} value={p.id}>{p.nome} – {p.comune}</option>)}
            </select>
          </label>
          <label>
            <span>Data di consegna</span>
            <input type="date" value={data} onChange={(e) => setData(e.target.value)} required />
          </label>
        </div>

        <fieldset className="righe">
          <legend>Prodotti</legend>
          {righe.map((r, i) => (
            <div className="riga" key={i}>
              <label className="largo">
                <span>Categoria</span>
                <select value={r.categoria_id} onChange={(e) => cambiaRiga(i, 'categoria_id', e.target.value)}>
                  <option value="">Scegli…</option>
                  {anagrafiche.categorie.map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
                </select>
              </label>
              <label className="largo">
                <span>Prodotto</span>
                <input
                  type="text"
                  placeholder="es. pasta di semola"
                  value={r.prodotto}
                  maxLength={200}
                  onChange={(e) => cambiaRiga(i, 'prodotto', e.target.value)}
                />
              </label>
              <label>
                <span>Quantità</span>
                <input
                  type="number"
                  min="0"
                  step="any"
                  value={r.quantita}
                  onChange={(e) => cambiaRiga(i, 'quantita', e.target.value)}
                />
              </label>
              <label>
                <span>Unità</span>
                <select value={r.unita} onChange={(e) => cambiaRiga(i, 'unita', e.target.value)}>
                  <option value="kg">kg</option>
                  <option value="pz">pezzi</option>
                </select>
              </label>
              {righe.length > 1 && (
                <button
                  type="button"
                  className="btn-link"
                  onClick={() => setRighe((rr) => rr.filter((_, j) => j !== i))}
                >
                  Togli
                </button>
              )}
            </div>
          ))}
          <button type="button" className="btn-secondario" onClick={() => setRighe((rr) => [...rr, rigaVuota()])}>
            + Aggiungi prodotto
          </button>
        </fieldset>

        <label className="nota">
          <span>Nota per l’operatore (facoltativa)</span>
          <textarea
            rows={3}
            maxLength={500}
            placeholder="es. disponibile dalle 9, scadenza a fine mese"
            value={nota}
            onChange={(e) => setNota(e.target.value)}
          />
          <small>Non scrivere nomi o numeri di telefono: la nota viene comunque ripulita dai dati personali.</small>
        </label>

        {errore && <p className="donatore-errore">{errore}</p>}

        <div className="donatore-azioni">
          <button type="submit" className="btn-primario" disabled={invio}>
            {invio ? 'Invio…' : 'Invia donazione'}
          </button>
        </div>
      </form>
    </div>
  );
}
