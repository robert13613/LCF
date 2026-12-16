import { useEffect, useState } from 'react';
import { useAuth } from '../../context/AuthContext.jsx';
import { getMieiTurni, inviaAssenza } from '../../services/volontarioApi.js';
import './MieiTurni.css';

const STATI_ATTIVI = ['pianificato', 'coperto', 'parziale'];

function formattaData(valore) {
  if (!valore) return 'Data non disponibile';
  const data = new Date(`${valore}T00:00:00`);
  return Number.isNaN(data.getTime())
    ? valore
    : new Intl.DateTimeFormat('it-IT', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).format(data);
}

function calcolaOre(turno) {
  if (turno.orePianificate != null) return Number(turno.orePianificate);
  if (!turno.oraInizio || !turno.oraFine) return null;
  const [inizioOre, inizioMinuti] = turno.oraInizio.split(':').map(Number);
  const [fineOre, fineMinuti] = turno.oraFine.split(':').map(Number);
  const durata = (fineOre * 60 + fineMinuti) - (inizioOre * 60 + inizioMinuti);
  return durata > 0 ? durata / 60 : null;
}

function etichettaStato(turno) {
  if (turno.assenzaSegnalata) return 'Assenza segnalata';
  const etichette = {
    pianificato: 'Pianificato',
    coperto: 'Coperto',
    parziale: 'Parziale',
    scoperto: 'Scoperto',
    sostituito: 'Sostituito',
  };
  return etichette[turno.stato] || turno.stato;
}

function dataNelFuturo(valore) {
  if (!valore) return false;
  const dataTurno = new Date(`${valore}T00:00:00`);
  const oggi = new Date();
  oggi.setHours(0, 0, 0, 0);
  return dataTurno >= oggi;
}

function TurnoCard({ turno, storico = false, onSegnalaAssenza }) {
  const orePianificate = calcolaOre(turno);
  const punto = turno.puntoNome
    ? `${turno.puntoNome} (${turno.puntoId || 'punto'})`
    : turno.puntoId || 'Punto di distribuzione non indicato';
  const ora = turno.oraInizio && turno.oraFine
    ? `${turno.oraInizio}–${turno.oraFine}`
    : turno.fascia || 'Fascia non indicata';
  const statoAttivo = STATI_ATTIVI.includes(turno.stato);

  return (
    <article className="turno-card">
      <div className="turno-card-main">
        <div className="turno-card-heading">
          <div>
            <p className="turno-data">{formattaData(turno.data)}</p>
            <h3>{punto}</h3>
          </div>
          <span className={`turno-badge stato-${turno.assenzaSegnalata ? 'assenza' : turno.stato}`}>
            {etichettaStato(turno)}
          </span>
        </div>
        <div className="turno-meta">
          <span><strong>Fascia oraria</strong>{ora}</span>
          {!storico && (
            <span><strong>Ore pianificate</strong>{orePianificate != null ? `${orePianificate} h` : 'Non indicate'}</span>
          )}
          {storico && (
            <span><strong>Ore effettive / pianificate</strong>
              {turno.oreEffettive != null ? `${turno.oreEffettive} h` : 'Non rilevate'}
              {orePianificate != null ? ` / ${orePianificate} h` : ''}
            </span>
          )}
        </div>
        {turno.assenzaSegnalata && turno.motivoAssenza && (
          <p className="assenza-motivo"><strong>Motivo:</strong> {turno.motivoAssenza}</p>
        )}
      </div>
      {!storico && statoAttivo && dataNelFuturo(turno.data) && !turno.assenzaSegnalata && (
        <button
          className="btn-assenza"
          type="button"
          onClick={() => onSegnalaAssenza(turno)}
          disabled={!turno.assegnazioneId}
          aria-label={`Segnala assenza per il turno del ${formattaData(turno.data)}`}
        >
          Non ci sarò
        </button>
      )}
    </article>
  );
}

export default function MieiTurni() {
  const { user } = useAuth();
  const [dati, setDati] = useState(null);
  const [fallback, setFallback] = useState(false);
  const [loading, setLoading] = useState(true);
  const [erroreCaricamento, setErroreCaricamento] = useState('');
  const [ricerca, setRicerca] = useState('');
  const [filtroStato, setFiltroStato] = useState('tutti');
  const [turnoSelezionato, setTurnoSelezionato] = useState(null);
  const [motivo, setMotivo] = useState('');
  const [erroreAssenza, setErroreAssenza] = useState('');
  const [invioInCorso, setInvioInCorso] = useState(false);

  useEffect(() => {
    let annullato = false;
    async function caricaTurni() {
      setLoading(true);
      setErroreCaricamento('');
      try {
        const risultato = await getMieiTurni();
        if (!annullato) {
          setDati(risultato.data);
          setFallback(risultato.fallback);
        }
      } catch (errore) {
        if (!annullato) {
          setErroreCaricamento(errore.message || 'Non è stato possibile caricare i tuoi turni.');
        }
      } finally {
        if (!annullato) setLoading(false);
      }
    }
    caricaTurni();
    return () => { annullato = true; };
  }, []);

  const prossimiTurni = dati?.prossimiTurni || [];
  const turniEffettuati = dati?.turniEffettuati || [];
  const stati = [...new Set(
    [...prossimiTurni, ...turniEffettuati].map((turno) => turno.assenzaSegnalata ? 'assenza_segnalata' : turno.stato),
  )];

  const filtraTurni = (turni) => turni.filter((turno) => {
    const query = ricerca.trim().toLocaleLowerCase('it-IT');
    const punto = `${turno.puntoNome || ''} ${turno.puntoId || ''}`.toLocaleLowerCase('it-IT');
    const stato = turno.assenzaSegnalata ? 'assenza_segnalata' : turno.stato;
    return (!query || punto.includes(query)) && (filtroStato === 'tutti' || stato === filtroStato);
  });
  const prossimiFiltrati = filtraTurni(prossimiTurni);
  const effettuatiFiltrati = filtraTurni(turniEffettuati);

  const apriSegnalazione = (turno) => {
    setTurnoSelezionato(turno);
    setMotivo('');
    setErroreAssenza('');
  };

  const confermaAssenza = async (evento) => {
    evento.preventDefault();
    const motivoPulito = motivo.trim();
    if (!motivoPulito) {
      setErroreAssenza('Inserisci il motivo dell’assenza per continuare.');
      return;
    }
    setInvioInCorso(true);
    setErroreAssenza('');
    try {
      await inviaAssenza(turnoSelezionato.assegnazioneId, motivoPulito);
      const aggiorna = (turni) => turni.map((turno) => (
        turno.assegnazioneId === turnoSelezionato.assegnazioneId
          ? { ...turno, stato: 'scoperto', assenzaSegnalata: true, motivoAssenza: motivoPulito }
          : turno
      ));
      setDati((corrente) => ({
        ...corrente,
        prossimiTurni: aggiorna(corrente.prossimiTurni || []),
        turniEffettuati: aggiorna(corrente.turniEffettuati || []),
      }));
      setTurnoSelezionato(null);
      setMotivo('');
    } catch (errore) {
      setErroreAssenza(errore.message || 'Non è stato possibile registrare l’assenza. Riprova.');
    } finally {
      setInvioInCorso(false);
    }
  };

  const nome = user?.nome || user?.email || 'Volontario/a';

  if (loading) {
    return <div className="miei-turni-page"><div className="miei-turni-panel stato-caricamento">Caricamento dei tuoi turni…</div></div>;
  }

  if (erroreCaricamento) {
    return (
      <div className="miei-turni-page">
        <div className="miei-turni-panel messaggio-errore" role="alert">{erroreCaricamento}</div>
      </div>
    );
  }

  return (
    <div className="miei-turni-page">
      {fallback && <div className="demo-banner" role="status">Dati dimostrativi · i turni mostrati non provengono dal database.</div>}

      <section className="volontario-hero">
        <div>
          <p className="sovratitolo">La tua area personale</p>
          <h1>I miei turni</h1>
          <p className="testo-benvenuto">Ciao {nome}, ecco i tuoi prossimi impegni e lo storico recente.</p>
        </div>
        <div className="volontario-identita">
          <span className="identita-label">Volontario</span>
          <strong>{user?.soggetto_id || dati?.volontario_id || 'Account personale'}</strong>
        </div>
      </section>

      <section className="turni-kpi-grid" aria-label="Riepilogo turni">
        <article className="turni-kpi-card">
          <span className="kpi-icon" aria-hidden="true">↗</span>
          <div><p>Prossimi turni</p><strong>{prossimiTurni.length}</strong></div>
        </article>
        <article className="turni-kpi-card">
          <span className="kpi-icon icona-storico" aria-hidden="true">✓</span>
          <div><p>Effettuati · ultimi 28 giorni</p><strong>{turniEffettuati.length}</strong></div>
        </article>
      </section>

      <section className="turni-filter-bar" aria-label="Filtra i turni">
        <label className="filtro-campo">
          <span>Cerca punto di distribuzione</span>
          <input
            type="search"
            value={ricerca}
            onChange={(evento) => setRicerca(evento.target.value)}
            placeholder="Es. PR01 o Torino"
          />
        </label>
        <label className="filtro-campo filtro-stato">
          <span>Stato</span>
          <select value={filtroStato} onChange={(evento) => setFiltroStato(evento.target.value)}>
            <option value="tutti">Tutti gli stati</option>
            {stati.map((stato) => (
              <option key={stato} value={stato}>{stato === 'assenza_segnalata' ? 'Assenza segnalata' : stato}</option>
            ))}
          </select>
        </label>
      </section>

      <section className="miei-turni-sezione">
        <div className="titolo-sezione">
          <div><p className="sovratitolo">Pianifica la tua settimana</p><h2>Prossimi turni</h2></div>
          <span className="conteggio-turni">{prossimiFiltrati.length} {prossimiFiltrati.length === 1 ? 'turno' : 'turni'}</span>
        </div>
        {prossimiFiltrati.length ? (
          <div className="turni-lista">
            {prossimiFiltrati.map((turno) => (
              <TurnoCard key={turno.assegnazioneId || turno.turnoId} turno={turno} onSegnalaAssenza={apriSegnalazione} />
            ))}
          </div>
        ) : (
          <div className="stato-vuoto"><span aria-hidden="true">☀</span><h3>Nessun prossimo turno</h3><p>Non hai turni futuri assegnati con i filtri selezionati.</p></div>
        )}
      </section>

      <section className="miei-turni-sezione">
        <div className="titolo-sezione">
          <div><p className="sovratitolo">La tua attività recente</p><h2>Turni effettuati <span>(ultimi 28 giorni)</span></h2></div>
          <span className="conteggio-turni">{effettuatiFiltrati.length} {effettuatiFiltrati.length === 1 ? 'turno' : 'turni'}</span>
        </div>
        {effettuatiFiltrati.length ? (
          <div className="turni-lista">
            {effettuatiFiltrati.map((turno) => (
              <TurnoCard key={turno.assegnazioneId || turno.turnoId} turno={turno} storico />
            ))}
          </div>
        ) : (
          <div className="stato-vuoto"><span aria-hidden="true">🌱</span><h3>Nessuno storico da mostrare</h3><p>Non risultano turni effettuati negli ultimi 28 giorni con i filtri selezionati.</p></div>
        )}
      </section>

      {turnoSelezionato && (
        <div className="modale-sfondo" role="presentation" onMouseDown={(evento) => {
          if (evento.target === evento.currentTarget && !invioInCorso) setTurnoSelezionato(null);
        }}>
          <section className="modale-assenza" role="dialog" aria-modal="true" aria-labelledby="titolo-modale-assenza">
            <button
              type="button"
              className="modale-chiudi"
              aria-label="Chiudi"
              disabled={invioInCorso}
              onClick={() => setTurnoSelezionato(null)}
            >×</button>
            <p className="sovratitolo">Aggiornamento turno</p>
            <h2 id="titolo-modale-assenza">Non ci sarò</h2>
            <p>Indica il motivo dell’assenza per il turno del {formattaData(turnoSelezionato.data)}. Il motivo è richiesto.</p>
            <form onSubmit={confermaAssenza}>
              <label className="filtro-campo" htmlFor="motivo-assenza">Motivo dell’assenza</label>
              <textarea
                id="motivo-assenza"
                value={motivo}
                onChange={(evento) => setMotivo(evento.target.value)}
                maxLength={300}
                rows={4}
                required
                autoFocus
                aria-invalid={Boolean(erroreAssenza)}
                aria-describedby={erroreAssenza ? 'errore-motivo-assenza' : undefined}
                placeholder="Scrivi brevemente il motivo…"
              />
              <div className="contatore-caratteri">{motivo.length}/300</div>
              {erroreAssenza && <p className="errore-form" id="errore-motivo-assenza" role="alert">{erroreAssenza}</p>}
              <div className="azioni-modale">
                <button type="button" className="btn-secondario" onClick={() => setTurnoSelezionato(null)} disabled={invioInCorso}>Annulla</button>
                <button type="submit" className="btn-conferma" disabled={invioInCorso || !motivo.trim()}>
                  {invioInCorso ? 'Invio in corso…' : 'Conferma assenza'}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
