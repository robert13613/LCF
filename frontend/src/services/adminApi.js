import { apiFetch } from './apiClient.js';

const FALLBACK_BANNER = 'Dati dimostrativi del contratto (endpoint backend in aggiornamento)';
const DEFAULT_PUNTO = 'PR03';
const USE_MOCK_ADMIN = import.meta.env.VITE_USE_MOCK_ADMIN === 'true';

const URGENCY_RANK = {
  scaduta: 0,
  alta: 1,
  media: 2,
  bassa: 3,
  nessuna: 4,
};

/**
 * Normalizza un parametro data per /api/impatto nel formato YYYY-MM-DD.
 * Converte valori YYYY-MM (es. da <input type="month">) in YYYY-MM-01.
 */
function normalizeDateParam(value) {
  if (!value) return '';
  const trimmed = String(value).trim();
  if (/^\d{4}-\d{2}$/.test(trimmed)) {
    return `${trimmed}-01`;
  }
  if (/^\d{4}-\d{2}-\d{2}$/.test(trimmed)) {
    return trimmed;
  }
  return '';
}

function round1(n) {
  return Math.round(n * 10) / 10;
}

function isAggregatePunto(punto) {
  return !punto || punto === 'tutti' || punto === 'Tutti i punti';
}

function computeTotaliScadenze(righe) {
  let kgInGiacenza = 0;
  let kgUrgenzaAlta = 0;
  let kgScaduti = 0;

  for (const r of righe) {
    const kg = Number(r.kg) || 0;
    kgInGiacenza += kg;
    if (r.urgenza === 'alta') kgUrgenzaAlta += kg;
    if (r.urgenza === 'scaduta') kgScaduti += kg;
  }

  return {
    kg_in_giacenza: round1(kgInGiacenza),
    kg_urgenza_alta: round1(kgUrgenzaAlta),
    kg_scaduti: round1(kgScaduti),
  };
}

function sortFefo(righe) {
  return [...righe].sort((a, b) => {
    const da = a.giorni_alla_scadenza ?? Number.POSITIVE_INFINITY;
    const db = b.giorni_alla_scadenza ?? Number.POSITIVE_INFINITY;
    if (da !== db) return da - db;
    return (URGENCY_RANK[a.urgenza] ?? 99) - (URGENCY_RANK[b.urgenza] ?? 99);
  });
}

function buildAggregatedScadenze(settimana) {
  const perCategoria = new Map();
  let donatoTot = 0;
  let distribuitoTot = 0;
  let forbiceMinTot = 0;
  let forbiceMaxTot = 0;

  for (const puntoData of Object.values(MOCK_SCADENZE_PER_PUNTO)) {
    const prev = puntoData.previsione_settimana_successiva;
    donatoTot += prev.donato_kg;
    distribuitoTot += prev.distribuito_kg;
    forbiceMinTot += prev.forbice_min_kg;
    forbiceMaxTot += prev.forbice_max_kg;

    for (const riga of puntoData.righe) {
      const existing = perCategoria.get(riga.categoria_id);
      if (!existing) {
        perCategoria.set(riga.categoria_id, { ...riga });
      } else {
        existing.kg = round1(existing.kg + riga.kg);
        existing.kg_stimato = existing.kg_stimato || riga.kg_stimato;
        existing.richiede_frigo = existing.richiede_frigo || riga.richiede_frigo;
        if (
          riga.scadenza_piu_vicina &&
          (!existing.scadenza_piu_vicina || riga.scadenza_piu_vicina < existing.scadenza_piu_vicina)
        ) {
          existing.scadenza_piu_vicina = riga.scadenza_piu_vicina;
        }
        if (
          riga.giorni_alla_scadenza !== null &&
          (existing.giorni_alla_scadenza === null || riga.giorni_alla_scadenza < existing.giorni_alla_scadenza)
        ) {
          existing.giorni_alla_scadenza = riga.giorni_alla_scadenza;
        }
        if ((URGENCY_RANK[riga.urgenza] ?? 99) < (URGENCY_RANK[existing.urgenza] ?? 99)) {
          existing.urgenza = riga.urgenza;
        }
      }
    }
  }

  const righe = sortFefo([...perCategoria.values()]);
  const totali = computeTotaliScadenze(righe);
  const donatoKg = round1(donatoTot);
  const distribuitoKg = round1(distribuitoTot);
  const forbiceMin = Math.round(forbiceMinTot);
  const forbiceMax = Math.round(forbiceMaxTot);

  return {
    data: {
      punto_id: 'tutti',
      punto_nome: 'Tutti i punti (rete aggregata)',
      settimana: settimana || '2026-10-26',
      righe,
      totali,
      previsione_settimana_successiva: {
        donato_kg: donatoKg,
        distribuito_kg: distribuitoKg,
        forbice_min_kg: forbiceMin,
        forbice_max_kg: forbiceMax,
        forbice_donato: `${forbiceMin} – ${forbiceMax} kg`,
        copertura_giorni: distribuitoKg > 0 ? round1(totali.kg_in_giacenza / (distribuitoKg / 7)) : 0,
        copertura_pct: distribuitoKg > 0 ? Math.round((donatoKg / distribuitoKg) * 100) : 0,
        modello: 'ridge_s (rete)',
      },
    },
    fallback: true,
  };
}

function buildMockScadenze(punto, settimana) {
  if (isAggregatePunto(punto)) {
    return buildAggregatedScadenze(settimana);
  }

  const puntoKey = MOCK_SCADENZE_PER_PUNTO[punto] ? punto : DEFAULT_PUNTO;
  const dataset = MOCK_SCADENZE_PER_PUNTO[puntoKey];
  const righe = sortFefo(dataset.righe);
  const totali = computeTotaliScadenze(righe);

  return {
    data: {
      punto_id: puntoKey,
      punto_nome: dataset.nome,
      settimana: settimana || '2026-10-26',
      righe,
      totali,
      previsione_settimana_successiva: {
        ...dataset.previsione_settimana_successiva,
      },
    },
    fallback: true,
  };
}

function buildMockTrasferimenti(punto, settimana) {
  const lista = isAggregatePunto(punto)
    ? MOCK_TRASFERIMENTI
    : MOCK_TRASFERIMENTI.filter((t) => t.da_punto_id === punto || t.a_punto_id === punto);

  return {
    data: {
      settimana: settimana || '2026-10-26',
      trasferimenti: lista.map((item) => ({ ...item })),
    },
    fallback: true,
  };
}

function buildMockImpatto(da = '', a = '', punto = '') {
  const daMese = normalizeDateParam(da).slice(0, 7);
  const aMese = normalizeDateParam(a).slice(0, 7);
  const puntoFactor = PUNTO_SHARE_IMPATTO[punto] ?? 1;

  const mensile = MOCK_IMPATTO_MENSILE
    .filter((m) => {
      if (daMese && m.mese < daMese) return false;
      if (aMese && m.mese > aMese) return false;
      return true;
    })
    .map((m) => ({
      mese: m.mese,
      kg_recuperati: round1(m.kg_recuperati * puntoFactor),
      kg_distribuiti_stimati: round1(m.kg_distribuiti_stimati * puntoFactor),
      kg_scartati: round1(m.kg_scartati * puntoFactor),
      pasti_equivalenti: Math.round(m.pasti_equivalenti * puntoFactor),
      ore_volontariato: round1(m.ore_volontariato * puntoFactor),
      tasso_scopertura_turni: m.tasso_scopertura_turni,
      nuclei_attivi: Math.round(m.nuclei_attivi * puntoFactor),
      persone_raggiunte: Math.round(m.persone_raggiunte * puntoFactor),
      minori_raggiunti: Math.round(m.minori_raggiunti * puntoFactor),
    }));

  const count = mensile.length;
  let kgRecuperati = 0;
  let kgDistribuiti = 0;
  let kgScartati = 0;
  let pastiEquivalenti = 0;
  let oreVolontariato = 0;
  let sumScopertura = 0;
  let sumNuclei = 0;
  let sumPersone = 0;
  let sumMinori = 0;

  for (const m of mensile) {
    kgRecuperati += m.kg_recuperati;
    kgDistribuiti += m.kg_distribuiti_stimati;
    kgScartati += m.kg_scartati;
    pastiEquivalenti += m.pasti_equivalenti;
    oreVolontariato += m.ore_volontariato;
    sumScopertura += m.tasso_scopertura_turni;
    sumNuclei += m.nuclei_attivi;
    sumPersone += m.persone_raggiunte;
    sumMinori += m.minori_raggiunti;
  }

  kgRecuperati = round1(kgRecuperati);
  kgDistribuiti = round1(kgDistribuiti);
  kgScartati = round1(kgScartati);
  oreVolontariato = round1(oreVolontariato);

  return {
    data: {
      periodo: {
        da: mensile[0]?.mese ?? daMese ?? '',
        a: mensile[count - 1]?.mese ?? aMese ?? '',
      },
      punto_id: isAggregatePunto(punto) ? null : punto,
      totali: {
        kg_recuperati: kgRecuperati,
        kg_distribuiti_stimati: kgDistribuiti,
        kg_scartati: kgScartati,
        tasso_spreco: kgRecuperati > 0 ? Number((kgScartati / kgRecuperati).toFixed(3)) : 0,
        pasti_equivalenti: pastiEquivalenti,
        ore_volontariato: oreVolontariato,
        tasso_scopertura_turni: count > 0 ? Number((sumScopertura / count).toFixed(3)) : 0,
        nuclei_attivi: count > 0 ? Math.round(sumNuclei / count) : 0,
        persone_raggiunte: count > 0 ? Math.round(sumPersone / count) : 0,
        minori_raggiunti: count > 0 ? Math.round(sumMinori / count) : 0,
      },
      mensile,
      ipotesi: {
        kg_per_pasto: 0.5,
        note: [
          '1 pasto equivalente = 0,5 kg netti distribuiti',
          'I KPI totali si ricalcolano dinamicamente sui mesi e sul punto filtrati',
        ],
      },
    },
    fallback: true,
  };
}

export async function getScadenze(punto = DEFAULT_PUNTO, settimana = '') {
  if (USE_MOCK_ADMIN) {
    return buildMockScadenze(punto, settimana);
  }

  const puntoValido = /^PR\d{2}$/.test(punto) ? punto : DEFAULT_PUNTO;

  try {
    const params = new URLSearchParams();
    params.set('punto', puntoValido);
    if (settimana) params.set('settimana', settimana);
    const data = await apiFetch(`/api/scadenze?${params.toString()}`);
    return { data, fallback: false };
  } catch {
    return buildMockScadenze(punto, settimana);
  }
}

export async function getTrasferimenti(punto = DEFAULT_PUNTO, settimana = '') {
  if (USE_MOCK_ADMIN) {
    return buildMockTrasferimenti(punto, settimana);
  }

  try {
    const params = new URLSearchParams();
    if (/^PR\d{2}$/.test(punto)) params.set('punto', punto);
    if (settimana) params.set('settimana', settimana);
    const qs = params.toString();
    const data = await apiFetch(`/api/trasferimenti${qs ? `?${qs}` : ''}`);
    return { data, fallback: false };
  } catch {
    return buildMockTrasferimenti(punto, settimana);
  }
}

export async function getImpatto(da = '', a = '', punto = '') {
  if (USE_MOCK_ADMIN) {
    return buildMockImpatto(da, a, punto);
  }

  try {
    const params = new URLSearchParams();

    const daValido = normalizeDateParam(da);
    const aValido = normalizeDateParam(a);
    if (daValido) params.set('da', daValido);
    if (aValido) params.set('a', aValido);
    if (/^PR\d{2}$/.test(punto)) params.set('punto', punto);

    const qs = params.toString();
    const data = await apiFetch(`/api/impatto${qs ? `?${qs}` : ''}`);
    return { data, fallback: false };
  } catch {
    return buildMockImpatto(da, a, punto);
  }
}

const MOCK_SCADENZE_PER_PUNTO = {
  PR01: {
    nome: 'PR01 - Torino Centro',
    previsione_settimana_successiva: {
      donato_kg: 420.0,
      distribuito_kg: 385.0,
      forbice_min_kg: 375,
      forbice_max_kg: 465,
      forbice_donato: '375 – 465 kg',
      copertura_giorni: 9.5,
      copertura_pct: 109,
      modello: 'ridge_s',
    },
    righe: [
      { categoria_id: 10, categoria: 'Frutta fresca di stagione', kg: 14.5, kg_stimato: false, scadenza_piu_vicina: '2026-10-25', giorni_alla_scadenza: -1, urgenza: 'scaduta', richiede_frigo: false },
      { categoria_id: 11, categoria: 'Latticini freschi', kg: 26.8, kg_stimato: false, scadenza_piu_vicina: '2026-10-27', giorni_alla_scadenza: 1, urgenza: 'alta', richiede_frigo: true },
      { categoria_id: 12, categoria: 'Carne e affettati confezionati', kg: 18.2, kg_stimato: false, scadenza_piu_vicina: '2026-10-29', giorni_alla_scadenza: 3, urgenza: 'media', richiede_frigo: true },
      { categoria_id: 1, categoria: 'Pasta e riso', kg: 310.0, kg_stimato: true, scadenza_piu_vicina: '2027-06-15', giorni_alla_scadenza: 232, urgenza: 'bassa', richiede_frigo: false },
      { categoria_id: 6, categoria: 'Latte UHT', kg: 155.0, kg_stimato: true, scadenza_piu_vicina: '2027-02-10', giorni_alla_scadenza: 107, urgenza: 'bassa', richiede_frigo: false },
    ],
  },
  PR02: {
    nome: 'PR02 - Porta Palazzo',
    previsione_settimana_successiva: {
      donato_kg: 510.0,
      distribuito_kg: 460.0,
      forbice_min_kg: 455,
      forbice_max_kg: 565,
      forbice_donato: '455 – 565 kg',
      copertura_giorni: 4.8,
      copertura_pct: 111,
      modello: 'xgb_m',
    },
    righe: [
      { categoria_id: 9, categoria: 'Verdura fresca', kg: 44.0, kg_stimato: false, scadenza_piu_vicina: '2026-10-26', giorni_alla_scadenza: 0, urgenza: 'alta', richiede_frigo: false },
      { categoria_id: 10, categoria: 'Frutta fresca di stagione', kg: 38.5, kg_stimato: false, scadenza_piu_vicina: '2026-10-27', giorni_alla_scadenza: 1, urgenza: 'alta', richiede_frigo: false },
      { categoria_id: 7, categoria: 'Pane e prodotti da forno', kg: 22.0, kg_stimato: false, scadenza_piu_vicina: '2026-10-28', giorni_alla_scadenza: 2, urgenza: 'media', richiede_frigo: false },
      { categoria_id: 3, categoria: 'Legumi in scatola', kg: 142.0, kg_stimato: true, scadenza_piu_vicina: '2027-09-30', giorni_alla_scadenza: 339, urgenza: 'bassa', richiede_frigo: false },
      { categoria_id: 14, categoria: 'Igiene personale', kg: 68.0, kg_stimato: true, scadenza_piu_vicina: null, giorni_alla_scadenza: null, urgenza: 'nessuna', richiede_frigo: false },
    ],
  },
  PR03: {
    nome: 'PR03 - San Salvario',
    previsione_settimana_successiva: {
      donato_kg: 310.0,
      distribuito_kg: 191.6,
      forbice_min_kg: 270,
      forbice_max_kg: 350,
      forbice_donato: '270 – 350 kg',
      copertura_giorni: 14.7,
      copertura_pct: 162,
      modello: 'ridge_s',
    },
    righe: [
      { categoria_id: 9, categoria: 'Verdura fresca', kg: 1.7, kg_stimato: false, scadenza_piu_vicina: '2026-10-26', giorni_alla_scadenza: 0, urgenza: 'alta', richiede_frigo: false },
      { categoria_id: 6, categoria: 'Latte UHT', kg: 228.0, kg_stimato: true, scadenza_piu_vicina: '2026-10-29', giorni_alla_scadenza: 3, urgenza: 'media', richiede_frigo: false },
      { categoria_id: 12, categoria: 'Carne e affettati confezionati', kg: 0.1, kg_stimato: false, scadenza_piu_vicina: '2026-10-29', giorni_alla_scadenza: 3, urgenza: 'media', richiede_frigo: true },
      { categoria_id: 8, categoria: 'Biscotti e merendine', kg: 106.1, kg_stimato: true, scadenza_piu_vicina: '2027-01-08', giorni_alla_scadenza: 74, urgenza: 'bassa', richiede_frigo: false },
      { categoria_id: 14, categoria: 'Igiene personale', kg: 66.5, kg_stimato: true, scadenza_piu_vicina: null, giorni_alla_scadenza: null, urgenza: 'nessuna', richiede_frigo: false },
    ],
  },
  PR04: {
    nome: 'PR04 - Barriera di Milano',
    previsione_settimana_successiva: {
      donato_kg: 245.0,
      distribuito_kg: 290.0,
      forbice_min_kg: 215,
      forbice_max_kg: 280,
      forbice_donato: '215 – 280 kg',
      copertura_giorni: 5.3,
      copertura_pct: 84,
      modello: 'ridge_s',
    },
    righe: [
      { categoria_id: 11, categoria: 'Latticini freschi', kg: 18.5, kg_stimato: false, scadenza_piu_vicina: '2026-10-27', giorni_alla_scadenza: 1, urgenza: 'alta', richiede_frigo: true },
      { categoria_id: 7, categoria: 'Pane e prodotti da forno', kg: 12.0, kg_stimato: false, scadenza_piu_vicina: '2026-10-28', giorni_alla_scadenza: 2, urgenza: 'media', richiede_frigo: false },
      { categoria_id: 2, categoria: 'Conserve di pomodoro', kg: 114.0, kg_stimato: true, scadenza_piu_vicina: '2027-04-20', giorni_alla_scadenza: 176, urgenza: 'bassa', richiede_frigo: false },
      { categoria_id: 1, categoria: 'Pasta e riso', kg: 76.0, kg_stimato: true, scadenza_piu_vicina: '2027-08-01', giorni_alla_scadenza: 279, urgenza: 'bassa', richiede_frigo: false },
    ],
  },
  PR07: {
    nome: 'PR07 - Aurora',
    previsione_settimana_successiva: {
      donato_kg: 185.0,
      distribuito_kg: 210.0,
      forbice_min_kg: 160,
      forbice_max_kg: 215,
      forbice_donato: '160 – 215 kg',
      copertura_giorni: 6.1,
      copertura_pct: 88,
      modello: 'ridge_s',
    },
    righe: [
      { categoria_id: 9, categoria: 'Verdura fresca', kg: 6.5, kg_stimato: false, scadenza_piu_vicina: '2026-10-25', giorni_alla_scadenza: -1, urgenza: 'scaduta', richiede_frigo: false },
      { categoria_id: 8, categoria: 'Biscotti e merendine', kg: 54.0, kg_stimato: true, scadenza_piu_vicina: '2026-11-18', giorni_alla_scadenza: 23, urgenza: 'bassa', richiede_frigo: false },
      { categoria_id: 3, categoria: 'Legumi in scatola', kg: 92.0, kg_stimato: true, scadenza_piu_vicina: '2027-05-12', giorni_alla_scadenza: 198, urgenza: 'bassa', richiede_frigo: false },
      { categoria_id: 14, categoria: 'Igiene personale', kg: 31.0, kg_stimato: true, scadenza_piu_vicina: null, giorni_alla_scadenza: null, urgenza: 'nessuna', richiede_frigo: false },
    ],
  },
};

const MOCK_TRASFERIMENTI = [
  {
    id: 57,
    da_punto_id: 'PR04',
    a_punto_id: 'PR01',
    categoria_id: 11,
    categoria: 'Latticini freschi',
    kg: 18.5,
    scadenza_piu_vicina: '2026-10-27',
    motivo: 'PR04 non ha frigorifero; PR01 ha frigorifero e domanda più alta.',
    messaggio_volontari: 'Ciao! Circa 18,5 kg di latticini scadono martedì: serve trasferimento da PR04 a PR01.',
    volontari_suggeriti: [{ volontario_id: 'V012', nome: 'Giulia R.' }],
    stato: 'suggerito',
  },
  {
    id: 61,
    da_punto_id: 'PR02',
    a_punto_id: 'PR03',
    categoria_id: 10,
    categoria: 'Frutta fresca di stagione',
    kg: 24.0,
    scadenza_piu_vicina: '2026-10-27',
    motivo: 'Surplus ortofrutta a PR02 Porta Palazzo; PR03 ha distribuzione attiva domattina.',
    messaggio_volontari: 'Disponibili 24 kg di frutta fresca a PR02 da portare a PR03 entro le 18:00.',
    volontari_suggeriti: [{ volontario_id: 'V019', nome: 'Marco T.' }],
    stato: 'suggerito',
  },
  {
    id: 64,
    da_punto_id: 'PR01',
    a_punto_id: 'PR02',
    categoria_id: 1,
    categoria: 'Pasta e riso',
    kg: 45.0,
    scadenza_piu_vicina: '2027-06-15',
    motivo: 'PR01 ha scorta elevata di secchi; PR02 registra forte richiesta di pacchi famiglia.',
    messaggio_volontari: 'Trasferimento programmato di 45 kg di pasta/riso da PR01 a PR02.',
    volontari_suggeriti: [{ volontario_id: 'V004', nome: 'Elena B.' }],
    stato: 'suggerito',
  },
  {
    id: 68,
    da_punto_id: 'PR03',
    a_punto_id: 'PR07',
    categoria_id: 6,
    categoria: 'Latte UHT',
    kg: 36.0,
    scadenza_piu_vicina: '2026-10-29',
    motivo: 'PR03 ha copertura >14 giorni sul latte; PR07 Aurora è sotto soglia minima.',
    messaggio_volontari: 'Richiesto spostamento di 36 kg di latte UHT da PR03 a PR07 prima di giovedì.',
    volontari_suggeriti: [{ volontario_id: 'V027', nome: 'Luca M.' }],
    stato: 'suggerito',
  },
];

const PUNTO_SHARE_IMPATTO = {
  PR01: 0.28,
  PR02: 0.24,
  PR03: 0.22,
  PR04: 0.15,
  PR07: 0.11,
};

const MOCK_IMPATTO_MENSILE = [
  { mese: '2025-09', kg_recuperati: 6120.0, kg_distribuiti_stimati: 5640.0, kg_scartati: 205.0, pasti_equivalenti: 11280, ore_volontariato: 980.0, tasso_scopertura_turni: 0.112, nuclei_attivi: 284, persone_raggiunte: 1080, minori_raggiunti: 290 },
  { mese: '2025-10', kg_recuperati: 6450.0, kg_distribuiti_stimati: 5980.0, kg_scartati: 215.0, pasti_equivalenti: 11960, ore_volontariato: 1035.0, tasso_scopertura_turni: 0.105, nuclei_attivi: 296, persone_raggiunte: 1125, minori_raggiunti: 302 },
  { mese: '2025-11', kg_recuperati: 6890.0, kg_distribuiti_stimati: 6390.0, kg_scartati: 224.0, pasti_equivalenti: 12780, ore_volontariato: 1090.0, tasso_scopertura_turni: 0.098, nuclei_attivi: 310, persone_raggiunte: 1180, minori_raggiunti: 316 },
  { mese: '2025-12', kg_recuperati: 7620.0, kg_distribuiti_stimati: 7110.0, kg_scartati: 248.0, pasti_equivalenti: 14220, ore_volontariato: 1240.0, tasso_scopertura_turni: 0.088, nuclei_attivi: 334, persone_raggiunte: 1270, minori_raggiunti: 342 },
  { mese: '2026-01', kg_recuperati: 6540.0, kg_distribuiti_stimati: 6040.0, kg_scartati: 210.0, pasti_equivalenti: 12080, ore_volontariato: 1050.0, tasso_scopertura_turni: 0.104, nuclei_attivi: 318, persone_raggiunte: 1210, minori_raggiunti: 325 },
  { mese: '2026-02', kg_recuperati: 6380.0, kg_distribuiti_stimati: 5910.0, kg_scartati: 198.0, pasti_equivalenti: 11820, ore_volontariato: 1015.0, tasso_scopertura_turni: 0.101, nuclei_attivi: 322, persone_raggiunte: 1228, minori_raggiunti: 330 },
  { mese: '2026-03', kg_recuperati: 7020.0, kg_distribuiti_stimati: 6510.0, kg_scartati: 218.0, pasti_equivalenti: 13020, ore_volontariato: 1140.0, tasso_scopertura_turni: 0.092, nuclei_attivi: 338, persone_raggiunte: 1290, minori_raggiunti: 348 },
  { mese: '2026-04', kg_recuperati: 7190.0, kg_distribuiti_stimati: 6680.0, kg_scartati: 222.0, pasti_equivalenti: 13360, ore_volontariato: 1165.0, tasso_scopertura_turni: 0.089, nuclei_attivi: 344, persone_raggiunte: 1312, minori_raggiunti: 354 },
  { mese: '2026-05', kg_recuperati: 7410.0, kg_distribuiti_stimati: 6870.0, kg_scartati: 230.0, pasti_equivalenti: 13740, ore_volontariato: 1195.0, tasso_scopertura_turni: 0.086, nuclei_attivi: 352, persone_raggiunte: 1345, minori_raggiunti: 362 },
  { mese: '2026-06', kg_recuperati: 7280.0, kg_distribuiti_stimati: 6720.0, kg_scartati: 236.0, pasti_equivalenti: 13440, ore_volontariato: 1150.0, tasso_scopertura_turni: 0.095, nuclei_attivi: 356, persone_raggiunte: 1360, minori_raggiunti: 368 },
  { mese: '2026-07', kg_recuperati: 6950.0, kg_distribuiti_stimati: 6410.0, kg_scartati: 242.0, pasti_equivalenti: 12820, ore_volontariato: 1105.0, tasso_scopertura_turni: 0.118, nuclei_attivi: 360, persone_raggiunte: 1375, minori_raggiunti: 371 },
  { mese: '2026-08', kg_recuperati: 6640.0, kg_distribuiti_stimati: 6130.0, kg_scartati: 228.0, pasti_equivalenti: 12260, ore_volontariato: 1045.0, tasso_scopertura_turni: 0.125, nuclei_attivi: 358, persone_raggiunte: 1368, minori_raggiunti: 369 },
  { mese: '2026-09', kg_recuperati: 7680.0, kg_distribuiti_stimati: 7140.0, kg_scartati: 229.0, pasti_equivalenti: 14280, ore_volontariato: 1260.0, tasso_scopertura_turni: 0.084, nuclei_attivi: 374, persone_raggiunte: 1430, minori_raggiunti: 386 },
  { mese: '2026-10', kg_recuperati: 7880.0, kg_distribuiti_stimati: 7340.0, kg_scartati: 230.0, pasti_equivalenti: 14680, ore_volontariato: 1300.0, tasso_scopertura_turni: 0.079, nuclei_attivi: 386, persone_raggiunte: 1475, minori_raggiunti: 398 },
];

//TURNI

export async function getTurni(punto = '', settimana = '') {
  if (USE_MOCK_ADMIN) {
    return buildMockTurni(punto, settimana);
  }

  try {
    const params = new URLSearchParams();
    if (/^PR\d{2}$/.test(punto)) params.set('punto', punto);
    if (settimana) params.set('settimana', settimana);
    const qs = params.toString();
    const data = await apiFetch(`/api/turni${qs ? `?${qs}` : ''}`);
    return { data, fallback: false };
  } catch {
    return buildMockTurni(punto, settimana);
  }
}

export async function getSostituti(assegnazioneId) {
  if (USE_MOCK_ADMIN) {
    return buildMockSostituti(assegnazioneId);
  }

  try {
    const data = await apiFetch(`/api/assegnazioni/${assegnazioneId}/sostituti`);
    return { data, fallback: false };
  } catch {
    return buildMockSostituti(assegnazioneId);
  }
}

//MOCK TURNI

function buildMockTurni(punto = '', settimana = '') {
  const lista = punto && /^PR\d{2}$/.test(punto)
    ? MOCK_TURNI.filter((t) => t.punto_id === punto)
    : MOCK_TURNI;

  const punti = [...new Set(lista.map((t) => t.punto_id))].map((pid) => ({
    punto_id: pid,
    termometro: MOCK_TERMOMETRO[pid] || 'basso',
  }));

  return {
    data: {
      settimana: settimana || '2026-10-26',
      riepilogo: {
        turni: lista.length,
        assegnazioni: lista.reduce((acc, t) => acc + (t.assegnazioni?.length || 0), 0),
        punti,
      },
      turni: lista,
    },
    fallback: true,
  };
}

function buildMockSostituti(assegnazioneId) {
  const trovato = MOCK_SOSTITUTI[assegnazioneId] || MOCK_SOSTITUTI.default;
  return { data: trovato, fallback: true };
}

const MOCK_TERMOMETRO = {
  PR01: 'medio',
  PR03: 'alto',
  PR02: 'basso',
  PR04: 'medio',
  PR07: 'basso',
};

const MOCK_TURNI = [
  {
    turno_id: 1702,
    punto_id: 'PR03',
    data: '2026-10-28',
    fascia: 'pomeriggio',
    ora_inizio: '14:30',
    ora_fine: '18:30',
    da_rinforzare: true,
    probabilita_scoperto: 0.41,
    assegnazioni: [
      { assegnazione_id: 'T04424', volontario_id: 'V010', nome: null, stato: 'coperto', ore_pianificate: 4.0 },
      { assegnazione_id: 'T04425', volontario_id: 'V017', nome: null, stato: 'scoperto', ore_pianificate: 4.0 },
    ],
  },
  {
    turno_id: 1703,
    punto_id: 'PR01',
    data: '2026-10-27',
    fascia: 'mattina',
    ora_inizio: '9:00',
    ora_fine: '13:00',
    da_rinforzare: false,
    probabilita_scoperto: 0.12,
    assegnazioni: [
      { assegnazione_id: 'T04430', volontario_id: 'V003', nome: null, stato: 'coperto', ore_pianificate: 4.0 },
    ],
  },
  {
    turno_id: 1704,
    punto_id: 'PR02',
    data: '2026-10-29',
    fascia: 'pomeriggio',
    ora_inizio: '14:00',
    ora_fine: '18:00',
    da_rinforzare: true,
    probabilita_scoperto: 0.33,
    assegnazioni: [
      { assegnazione_id: 'T04431', volontario_id: 'V021', nome: null, stato: 'parziale', ore_pianificate: 4.0 },
    ],
  },
];

const MOCK_SOSTITUTI = {
  T04425: {
    assegnazione_id: 'T04425',
    volontario_id: 'V017',
    turno: { turno_id: 1702, punto_id: 'PR03', data: '2026-10-28', fascia: 'pomeriggio', ora_inizio: '14:30', ora_fine: '18:30' },
    sostituti: [
      { posizione: 1, volontario_id: 'V024', nome: null, punteggio: 0.87, motivi: ['Punto preferito PR03', '9 turni negli ultimi 3 mesi', 'Presente nel 96% dei turni'] },
      { posizione: 2, volontario_id: 'V003', nome: null, punteggio: 0.74, motivi: ['Ha già fatto turni a PR03', 'Presente nel 92% dei turni'] },
      { posizione: 3, volontario_id: 'V038', nome: null, punteggio: 0.61, motivi: ['Punto preferito PR03'] },
    ],
  },
  T04431: {
    assegnazione_id: 'T04431',
    volontario_id: 'V021',
    turno: { turno_id: 1704, punto_id: 'PR02', data: '2026-10-29', fascia: 'pomeriggio', ora_inizio: '14:00', ora_fine: '18:00' },
    sostituti: [
      { posizione: 1, volontario_id: 'V011', nome: null, punteggio: 0.79, motivi: ['Disponibile nella stessa fascia', 'Presente nel 90% dei turni'] },
    ],
  },
  default: {
    assegnazione_id: 'T00000',
    volontario_id: 'V000',
    turno: { turno_id: 0, punto_id: 'PR03', data: '2026-10-28', fascia: 'pomeriggio', ora_inizio: '14:30', ora_fine: '18:30' },
    sostituti: [],
  },
};

export { FALLBACK_BANNER };
