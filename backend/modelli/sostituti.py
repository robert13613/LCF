"""Chi attivare: classifica dei volontari da chiamare per un turno scoperto o da rinforzare.

Origine: notebook W3_sostituti_rivisto (modello A, "regole operative").
Non e' un modello addestrato: e' un punteggio a regole, quindi non c'e' nessun file .joblib.
Test storico lug-ott 2024: il sostituto vero e' tra i primi 3 nel 53,5% dei casi (caso: 7,1%).

Come lo usa il backend
----------------------
1. Legge dal DB le assegnazioni (passate e pianificate) nel formato "turni piatto":
   una riga per assegnazione con le colonne
       id, data, punto_id, fascia, volontario_id, ore_effettive, stato, sostituto_id
   Query di esempio (schema v1.1):
       SELECT a.id, t.data, t.punto_id, t.fascia::text AS fascia, a.volontario_id,
              a.ore_effettive, a.stato::text AS stato, a.sostituto_id
       FROM solidale.assegnazione a JOIN solidale.turno t ON t.id = a.turno_id;
2. Chiama una delle due funzioni:
   - sostituti_per_assegnazione(...)  -> per un'assegnazione scoperta o a rischio
     (righe pronte per la tabella sostituto_suggerito);
   - rinforzi_per_turno(...)          -> per un turno "da rinforzare" (punto + data + fascia).
3. Scrive le righe nel DB. Il punteggio va da 0 a 1, i motivi sono una lista di frasi brevi.

Regole fisse
------------
- Mai proporre chi e' gia' impegnato nella stessa fascia dello stesso giorno (filtro rigido).
- Nei motivi nessuna percentuale di affidabilita' e nessun nome: solo codici volontario.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

MODELLO = "regole_sostituti"
VERSIONE = "1.0"

# Pesi del modello A (notebook W3_sostituti_rivisto, cella "Modello A")
PESI = {
    "stesso_punto": 4.0,
    "libero_slot": 2.5,
    "libero_giorno": 1.0,
    "affinita_fascia": 1.5,
    "storico_sost_norm": 1.0,
    "affidabilita": 0.8,
    "ore_ultimi_7g": -0.05,
}
# Punteggio massimo possibile (tutte le voci positive al massimo, zero ore lavorate):
# serve a portare il punteggio tra 0 e 1 in modo stabile, indipendente da quanti turni si calcolano insieme.
PUNTEGGIO_MAX = sum(v for v in PESI.values() if v > 0)

# Valori usati per un volontario senza storico (nuovo)
DEFAULT_NUOVO = {"tasso_coperto": 0.80, "tasso_scoperto": 0.10}

COLONNE_TURNI = ["id", "data", "punto_id", "fascia", "volontario_id", "ore_effettive", "stato", "sostituto_id"]


# ---------------------------------------------------------------------------
# 1. Statistiche dei volontari (solo dati passati)
# ---------------------------------------------------------------------------

@dataclass
class Statistiche:
    punto_principale: dict          # volontario -> punto dove fa piu' turni
    stats: dict                     # volontario -> {"tasso_coperto", "tasso_scoperto", "n_turni"}
    sost_counts: dict               # volontario -> n. sostituzioni fatte
    max_sost: int
    fascia_rate: dict               # (volontario, fascia) -> quota dei suoi turni in quella fascia


def _prepara_turni(turni: pd.DataFrame) -> pd.DataFrame:
    mancanti = [c for c in COLONNE_TURNI if c not in turni.columns]
    if mancanti:
        raise ValueError(f"Colonne mancanti nei turni: {mancanti}")
    df = turni.copy()
    df["data"] = pd.to_datetime(df["data"])
    return df.sort_values(["data", "punto_id", "fascia", "id"]).reset_index(drop=True)


def prepara_statistiche(storico: pd.DataFrame, prima_di=None, punto_preferito: dict | None = None) -> Statistiche:
    """Statistiche dei volontari calcolate solo sui turni con data < prima_di (se indicata).

    punto_preferito: facoltativo, {volontario_id: punto_id} dalla tabella volontario;
    si usa solo per chi non ha ancora turni nello storico.
    """
    df = _prepara_turni(storico)
    if prima_di is not None:
        df = df[df["data"] < pd.Timestamp(prima_di)]
    sost = df[df["stato"] == "sostituito"]

    punto_principale = df.groupby("volontario_id")["punto_id"].agg(lambda s: s.mode()[0]).to_dict()
    if punto_preferito:
        for v, p in punto_preferito.items():
            if v not in punto_principale and p:
                punto_principale[v] = p

    stats = df.groupby("volontario_id").agg(
        n_turni=("id", "count"),
        tasso_coperto=("stato", lambda s: (s == "coperto").mean()),
        tasso_scoperto=("stato", lambda s: (s == "scoperto").mean()),
    ).to_dict("index")
    sost_counts = sost["sostituto_id"].value_counts().to_dict()
    max_sost = max(sost_counts.values()) if sost_counts else 1
    fascia_rate = (df.groupby(["volontario_id", "fascia"]).size() / df.groupby("volontario_id").size()).to_dict()
    return Statistiche(punto_principale, stats, sost_counts, max_sost, fascia_rate)


# ---------------------------------------------------------------------------
# 2. Calendario: chi e' gia' impegnato e quante ore ha fatto di recente
# ---------------------------------------------------------------------------

@dataclass
class Calendario:
    occupati_fascia: dict           # (data, fascia) -> set di volontari
    occupati_giorno: dict           # data -> set di volontari
    ore: dict = field(default_factory=dict)   # volontario -> (date, ore_effettive)


def prepara_calendario(turni: pd.DataFrame, conta_sostituti: bool = True) -> Calendario:
    """Calendario da tutte le assegnazioni note (passate e pianificate).

    conta_sostituti=True (uso normale): chi ha gia' accettato una sostituzione conta come impegnato.
    conta_sostituti=False: solo per la verifica storica, dove il sostituto vero e' la risposta da indovinare.
    """
    df = _prepara_turni(turni)
    occ = df[["data", "fascia", "volontario_id"]]
    if conta_sostituti:
        s = df.loc[df["sostituto_id"].notna(), ["data", "fascia", "sostituto_id"]].rename(columns={"sostituto_id": "volontario_id"})
        occ = pd.concat([occ, s], ignore_index=True)
    occupati_fascia = occ.groupby(["data", "fascia"])["volontario_id"].apply(set).to_dict()
    occupati_giorno = occ.groupby("data")["volontario_id"].apply(set).to_dict()
    ore = {v: (g["data"].values, g["ore_effettive"].fillna(0.0).astype(float).values)
           for v, g in df.groupby("volontario_id")}
    return Calendario(occupati_fascia, occupati_giorno, ore)


def _ore_ultimi_7g(cal: Calendario, vol, dt) -> float:
    if vol not in cal.ore:
        return 0.0
    date, ore = cal.ore[vol]
    dt64 = np.datetime64(pd.Timestamp(dt))
    mask = (date >= dt64 - np.timedelta64(7, "D")) & (date < dt64)
    return float(ore[mask].sum())


# ---------------------------------------------------------------------------
# 3. Candidati, punteggio e motivi
# ---------------------------------------------------------------------------

def tabella_candidati(turni_da_coprire: pd.DataFrame, st: Statistiche, cal: Calendario, volontari) -> pd.DataFrame:
    """Una riga per (turno da coprire, candidato) con le variabili del punteggio.

    turni_da_coprire: colonne id, data, punto_id, fascia, volontario_id (chi manca; None per un rinforzo).
    volontari: elenco dei codici volontario attivi.
    """
    righe = []
    for _, t in turni_da_coprire.iterrows():
        dt = pd.Timestamp(t["data"])
        occ_f = cal.occupati_fascia.get((dt, t["fascia"]), set())
        occ_g = cal.occupati_giorno.get(dt, set())
        for cand in volontari:
            if cand == t["volontario_id"]:
                continue
            s = st.stats.get(cand, DEFAULT_NUOVO)
            righe.append({
                "turno_id": t["id"],
                "data": dt,
                "punto_id": t["punto_id"],
                "fascia": t["fascia"],
                "volontario_assente": t["volontario_id"],
                "candidato": cand,
                "stesso_punto": int(st.punto_principale.get(cand) == t["punto_id"]),
                "libero_slot": int(cand not in occ_f),
                "libero_giorno": int(cand not in occ_g),
                "affinita_fascia": float(st.fascia_rate.get((cand, t["fascia"]), 0.0)),
                "affidabilita": float(s["tasso_coperto"]),
                "storico_sost_norm": st.sost_counts.get(cand, 0) / st.max_sost,
                "ore_ultimi_7g": _ore_ultimi_7g(cal, cand, dt),
            })
    return pd.DataFrame(righe)


def punteggio_grezzo(df: pd.DataFrame) -> pd.Series:
    return sum(peso * df[col] for col, peso in PESI.items())


def motivi(r) -> list[str]:
    """Frasi brevi mostrate nell'app cosi' come sono (colonna motivi text[])."""
    out = [f"Stesso punto ({r['punto_id']})" if r["stesso_punto"] == 1 else "Disponibile da altro punto"]
    out.append("libero tutto il giorno" if (r["libero_slot"] == 1 and r["libero_giorno"] == 1) else "libero nella fascia")
    if r["affinita_fascia"] >= 0.45:
        out.append("fascia abituale")
    if r["ore_ultimi_7g"] <= 4.0:
        out.append(f"carico leggero ({r['ore_ultimi_7g']:.0f}h/7gg)")
    else:
        out.append(f"carico recente {r['ore_ultimi_7g']:.0f}h/7gg")
    return out


def classifica(turni_da_coprire: pd.DataFrame, st: Statistiche, cal: Calendario, volontari, n: int = 3) -> pd.DataFrame:
    """Primi n candidati per ogni turno, con il filtro rigido su chi e' gia' in turno nella fascia."""
    cand = tabella_candidati(turni_da_coprire, st, cal, volontari)
    if cand.empty:
        return cand
    cand = cand[cand["libero_slot"] == 1].copy()
    cand["punteggio_raw"] = punteggio_grezzo(cand)
    top = (cand.sort_values(["turno_id", "punteggio_raw"], ascending=[True, False])
               .groupby("turno_id", as_index=False).head(n).copy())
    top["posizione"] = top.groupby("turno_id").cumcount() + 1
    top["punteggio"] = (top["punteggio_raw"] / PUNTEGGIO_MAX).clip(0, 1).round(3)
    top["motivi"] = top.apply(motivi, axis=1)
    return top


# ---------------------------------------------------------------------------
# 4. Punti di ingresso per il backend
# ---------------------------------------------------------------------------

def _volontari_default(turni: pd.DataFrame) -> list:
    return sorted(turni["volontario_id"].dropna().unique())


def sostituti_per_assegnazione(assegnazioni_da_coprire: pd.DataFrame, turni: pd.DataFrame, oggi=None,
                               volontari=None, punto_preferito=None, n: int = 3,
                               conta_sostituti: bool = True) -> pd.DataFrame:
    """Righe per la tabella sostituto_suggerito.

    assegnazioni_da_coprire: le assegnazioni scoperte o a rischio (stesse colonne dei turni).
    turni: tutte le assegnazioni note (storico + pianificate), per statistiche e calendario.
    oggi: le statistiche usano solo i turni prima di questa data (default: oggi).
    volontari: codici dei volontari attivi (tabella volontario, attivo = true). Default: tutti quelli nello storico.
    n: quanti suggerimenti per assegnazione (la tabella ne accetta al massimo 5).
    """
    if not 1 <= n <= 5:
        raise ValueError("n deve essere tra 1 e 5 (vincolo della tabella sostituto_suggerito)")
    oggi = pd.Timestamp(oggi) if oggi is not None else pd.Timestamp.today().normalize()
    volontari = list(volontari) if volontari is not None else _volontari_default(turni)
    st = prepara_statistiche(turni, prima_di=oggi, punto_preferito=punto_preferito)
    cal = prepara_calendario(turni, conta_sostituti=conta_sostituti)
    da_coprire = assegnazioni_da_coprire.copy()
    da_coprire["data"] = pd.to_datetime(da_coprire["data"])
    top = classifica(da_coprire, st, cal, volontari, n=n)
    if top.empty:
        return pd.DataFrame(columns=["assegnazione_id", "volontario_id", "posizione", "punteggio", "motivi", "modello", "versione"])
    out = top.rename(columns={"turno_id": "assegnazione_id", "candidato": "volontario_id"})
    out["modello"], out["versione"] = MODELLO, VERSIONE
    return out[["assegnazione_id", "volontario_id", "posizione", "punteggio", "motivi", "modello", "versione"]].reset_index(drop=True)


def rinforzi_per_turno(punto_id: str, data, fascia: str, turni: pd.DataFrame, oggi=None,
                       volontari=None, punto_preferito=None, n: int = 3) -> pd.DataFrame:
    """Primi n volontari da attivare per rinforzare un turno (nessun assente).

    Esclude chi e' gia' impegnato in quella fascia, compresi i volontari gia' assegnati al turno.
    """
    data = pd.Timestamp(data)
    turno = pd.DataFrame([{"id": f"{punto_id}-{data.date()}-{fascia.split()[0]}", "data": data,
                           "punto_id": punto_id, "fascia": fascia, "volontario_id": None}])
    oggi = pd.Timestamp(oggi) if oggi is not None else pd.Timestamp.today().normalize()
    volontari = list(volontari) if volontari is not None else _volontari_default(turni)
    st = prepara_statistiche(turni, prima_di=oggi, punto_preferito=punto_preferito)
    cal = prepara_calendario(turni, conta_sostituti=True)
    top = classifica(turno, st, cal, volontari, n=n)
    if top.empty:
        return pd.DataFrame(columns=["punto_id", "data", "fascia", "volontario_id", "posizione", "punteggio", "motivi", "modello", "versione"])
    out = top.rename(columns={"candidato": "volontario_id"})
    out["modello"], out["versione"] = MODELLO, VERSIONE
    return out[["punto_id", "data", "fascia", "volontario_id", "posizione", "punteggio", "motivi", "modello", "versione"]].reset_index(drop=True)
