import { apiFetch } from './apiClient.js';

const FALLBACK_BANNER = 'Dati dimostrativi: il servizio non è al momento disponibile.';

function aggiungiGiorni(data, giorni) {
  const risultato = new Date(data);
  risultato.setDate(risultato.getDate() + giorni);
  return risultato;
}

function formatoData(data) {
  const anno = data.getFullYear();
  const mese = String(data.getMonth() + 1).padStart(2, '0');
  const giorno = String(data.getDate()).padStart(2, '0');
  return `${anno}-${mese}-${giorno}`;
}

// "Oggi" dell'app: in demo il backend vive in un'altra settimana (DATA_RIFERIMENTO), quindi non si usa
// la data del PC. Il backend, senza 'dal', risponde dal lunedì della sua settimana di riferimento.
let OGGI_APP = null;

function oggiReale() {
  const d = new Date();
  return new Date(d.getFullYear(), d.getMonth(), d.getDate());
}

/** Oggi secondo il backend (demo) oppure oggi vero. */
export function oggiApp() {
  return new Date(OGGI_APP || oggiReale());
}

async function caricaOggiApp() {
  try {
    const r = await apiFetch('/api/miei-turni?giorni=1');
    if (r?.dal) {
      const lunedi = new Date(`${r.dal}T00:00:00`);
      const giorni = (oggiReale() - lunedi) / 86400000;
      // Se il lunedì del backend è quello della settimana vera, vale la data vera; altrimenti siamo in demo.
      OGGI_APP = giorni >= 0 && giorni < 7 ? oggiReale() : lunedi;
    }
  } catch {
    OGGI_APP = null;
  }
}

function creaDatiDimostrativi() {
  const oggi = new Date();
  const inizio = new Date(oggi.getFullYear(), oggi.getMonth(), oggi.getDate());
  const domani = formatoData(aggiungiGiorni(inizio, 2));
  const passato = formatoData(aggiungiGiorni(inizio, -5));

  return {
    volontario_id: 'V008',
    punto_preferito_id: 'PR01',
    dal: formatoData(inizio),
    al: formatoData(aggiungiGiorni(inizio, 27)),
    miei_turni: [
      {
        turno_id: 1651,
        assegnazione_id: 'T03912',
        punto_id: 'PR01',
        data: domani,
        fascia: 'mattina',
        ora_inizio: '08:30',
        ora_fine: '12:30',
        stato: 'pianificato',
        in_turno: 3,
      },
      {
        turno_id: 1648,
        assegnazione_id: 'T03911',
        punto_id: 'PR01',
        data: passato,
        fascia: 'mattina',
        ora_inizio: '08:30',
        ora_fine: '12:30',
        stato: 'coperto',
        in_turno: 3,
        ore_effettive: null,
      },
    ],
    serve_una_mano: [],
  };
}

function normalizzaTurno(turno) {
  return {
    ...turno,
    assegnazioneId: turno.assegnazione_id ?? turno.id_assegnazione ?? null,
    turnoId: turno.turno_id ?? turno.id_turno ?? null,
    puntoId: turno.punto_id ?? turno.punto_distribuzione_id ?? null,
    puntoNome: turno.punto_nome ?? turno.nome_punto ?? null,
    data: turno.data ?? null,
    fascia: turno.fascia ?? null,
    oraInizio: turno.ora_inizio ?? null,
    oraFine: turno.ora_fine ?? null,
    orePianificate: turno.ore_pianificate ?? null,
    oreEffettive: turno.ore_effettive ?? null,
    stato: String(turno.stato ?? 'pianificato').toLowerCase(),
  };
}

function dividiTurni(payload) {
  const oggi = oggiApp();
  const limiteStorico = new Date(oggi);
  limiteStorico.setDate(limiteStorico.getDate() - 28);

  const mieiTurni = (Array.isArray(payload?.miei_turni) ? payload.miei_turni : [])
    .map(normalizzaTurno);
  const prossimiTurni = mieiTurni
    .filter((turno) => turno.data && new Date(`${turno.data}T00:00:00`) >= oggi)
    .sort((a, b) => a.data.localeCompare(b.data) || String(a.fascia).localeCompare(String(b.fascia)));
  const turniEffettuati = mieiTurni
    .filter((turno) => {
      if (!turno.data) return false;
      const dataTurno = new Date(`${turno.data}T00:00:00`);
      return dataTurno < oggi && dataTurno >= limiteStorico;
    })
    .sort((a, b) => b.data.localeCompare(a.data) || String(a.fascia).localeCompare(String(b.fascia)));

  return { ...payload, prossimiTurni, turniEffettuati };
}

/** Legge e separa i turni assegnati secondo la data locale corrente. */
export async function getMieiTurni() {
  await caricaOggiApp();
  const oggiLocale = oggiApp();
  const primoGiornoStorico = formatoData(aggiungiGiorni(oggiLocale, -27));
  const oggiIso = formatoData(oggiLocale);

  try {
    const [storico, futuri] = await Promise.all([
      apiFetch(`/api/miei-turni?dal=${primoGiornoStorico}&giorni=28`),
      apiFetch(`/api/miei-turni?dal=${oggiIso}&giorni=28`),
    ]);
    const assegnazioni = new Map();
    [...(storico?.miei_turni || []), ...(futuri?.miei_turni || [])].forEach((turno) => {
      const chiave = turno.assegnazione_id ?? `${turno.turno_id}-${turno.data}`;
      assegnazioni.set(chiave, turno);
    });
    const payload = {
      ...futuri,
      miei_turni: [...assegnazioni.values()],
    };
    return { data: dividiTurni(payload), fallback: false };
  } catch (error) {
    if (!error.status || error.status >= 500) {
      return { data: dividiTurni(creaDatiDimostrativi()), fallback: true, banner: FALLBACK_BANNER };
    }
    throw error;
  }
}

/** Segnala l'assenza del volontario per una specifica assegnazione. */
export async function inviaAssenza(assegnazioneId, motivo) {
  return apiFetch(`/api/assegnazioni/${encodeURIComponent(assegnazioneId)}/assenza`, {
    method: 'POST',
    body: JSON.stringify({ motivo }),
  });
}

export { FALLBACK_BANNER };
