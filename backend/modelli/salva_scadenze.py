"""Salva-scadenze: trasferimenti suggeriti, ogni lunedi', della merce vicina alla scadenza.

Origine: notebook W3_trasferimenti_rivisto. Non e' un modello addestrato ma un motore a regole
con vincoli (frigo, giorni di apertura, capienza, chiusura estiva): nessun file .joblib.
Ipotesi in uso: "ottimistico" (la destinazione assorbe fino a 1,25 volte il suo flusso abituale),
soglia minima 10 kg. Simulazione lug-ott 2026: 115 trasferimenti, 321 kg salvati (19,9% dello
spreco da scadenza), zero violazioni; sui due anni 18,7%.

Come lo usa il backend
----------------------
Ogni lunedi', dopo il caricamento delle giacenze:
    righe = esegui(giacenze, scarti, donazioni, righe_donazione, punti, beneficiari, lunedi)
e scrive `righe` nella tabella trasferimento_suggerito (stato = 'suggerito').

Tabelle lette (schema v1.1), con le colonne usate:
    giacenza:        data_rilevazione, punto_id, categoria_id, kg, scadenza_piu_vicina
    scarto:          data, punto_id, categoria_id, kg, causale
    donazione:       id, data, punto_id
    donazione_riga:  donazione_id, categoria_id, kg
    punto_ritiro:    id, nome, capienza_kg, frigorifero
    beneficiario:    punto_riferimento_id (o punto_id), n_componenti, stato_scheda
Facoltative: punto_apertura (giorni di apertura) e categoria_prodotto (nomi da mostrare).

Nota: la colonna del DB si chiama messaggio_volontari, ma i trasferimenti li fanno gli operatori:
il testo e' scritto per loro. Nessun nome di persona nel messaggio.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

MODELLO = "regole_salva_scadenze"
VERSIONE = "1.0"

ASSORBIMENTO_DEFAULT = "ottimistico"
SOGLIA_KG = {"prudente": 3.0, "ottimistico": 10.0}   # soglia minima per trasferimento, scelta nel notebook

# Giorni di apertura (0 = lunedi'), dall'anagrafica dei punti. Se il backend passa la tabella
# punto_apertura, si usa quella (vedi aperture_da_db).
APERTURE_DEFAULT = {
    "PR01": [1, 3, 5],  # Mar/Gio/Sab
    "PR02": [0, 2, 4],  # Lun/Mer/Ven
    "PR03": [2, 5],     # Mer/Sab
    "PR04": [1, 4],     # Mar/Ven
    "PR05": [3, 5],     # Gio/Sab
    "PR06": [0, 3],     # Lun/Gio
    "PR07": [2, 4],     # Mer/Ven
}
# Chiusura estiva ricavata dai dati (Chieri e Venaria, 10-24 agosto): da confermare con la committente
CHIUSURE_ESTIVE = {"PR05": (8, 10, 24), "PR07": (8, 10, 24)}   # punto -> (mese, giorno_da, giorno_a)

# Categorie (id della tabella categoria_prodotto)
CAT_FRIGO = {2, 3}              # carne/affettati e latticini freschi: destinazione con frigo obbligatoria
CAT_FRESCHI = {1, 2, 3, 4, 5}   # urgenti se scadono entro 7 giorni
CAT_SEMIDEP = {6, 12, 13}       # urgenti se scadono entro 14 giorni

CAPIENZA_PR06 = None            # Nichelino: capienza mancante in anagrafica. None = stima dai dati (95deg percentile)


# ---------------------------------------------------------------------------
# 1. Parametri calibrati sui dati passati
# ---------------------------------------------------------------------------

@dataclass
class Parametri:
    smaltimento_sett: dict   # (punto, categoria) -> kg che il punto smaltisce in una settimana
    capienza: dict           # punto -> capienza operativa (kg)
    frigo: dict              # punto -> ha il frigo
    persone: dict            # punto -> persone assistite attive
    nomi: dict               # punto -> nome
    aperture: dict           # punto -> giorni di apertura (0 = lunedi')
    calibrato_fino_a: pd.Timestamp
    settimane: float


def aperture_da_db(punto_apertura: pd.DataFrame) -> dict:
    """Converte la tabella punto_apertura (giorno_settimana 1 = lunedi') nel formato interno."""
    return (punto_apertura.assign(g=punto_apertura["giorno_settimana"].astype(int) - 1)
            .groupby("punto_id")["g"].apply(lambda s: sorted(set(s))).to_dict())


def _date(df, col):
    df = df.copy()
    df[col] = pd.to_datetime(df[col])
    return df


def calibra(giacenze, scarti, donazioni, righe_donazione, punti, beneficiari, prima_di,
            aperture: dict | None = None, capienza_pr06=CAPIENZA_PR06) -> Parametri:
    """Calcola smaltimento settimanale e capienza usando solo i dati precedenti a `prima_di`."""
    prima_di = pd.Timestamp(prima_di)
    giac = _date(giacenze, "data_rilevazione")
    sca = _date(scarti, "data")
    don = _date(donazioni, "data")

    giac_tr = giac[giac["data_rilevazione"] < prima_di]
    sca_tr = sca[sca["data"] < prima_di]
    don_tr = don[don["data"] < prima_di]
    dm = righe_donazione.merge(don_tr[["id", "data", "punto_id"]], left_on="donazione_id", right_on="id")

    # 1. smaltimento netto settimanale per (punto, categoria) = donato - scartato, minimo 0,5 kg
    settimane = max(1.0, (prima_di - don_tr["data"].min()).days / 7.0)
    don_wk = dm.groupby(["punto_id", "categoria_id"])["kg"].sum() / settimane
    sca_wk = sca_tr.groupby(["punto_id", "categoria_id"])["kg"].sum() / settimane
    smaltimento = don_wk.sub(sca_wk, fill_value=0.0).clip(lower=0.5).to_dict()

    # 2. capienza operativa: la maggiore tra anagrafica e 95deg percentile delle giacenze
    g_tot = giac_tr.groupby(["data_rilevazione", "punto_id"])["kg"].sum().unstack()
    capienza = {}
    for _, r in punti.iterrows():
        pid = r["id"]
        p95 = float(g_tot[pid].quantile(0.95)) if pid in g_tot.columns else np.nan
        if pd.isna(r["capienza_kg"]):
            capienza[pid] = float(capienza_pr06) if (pid == "PR06" and capienza_pr06) else round(p95, 0)
        else:
            capienza[pid] = round(max(float(r["capienza_kg"]), p95), 0) if not np.isnan(p95) else float(r["capienza_kg"])

    col_punto = "punto_riferimento_id" if "punto_riferimento_id" in beneficiari.columns else "punto_id"
    persone = beneficiari[beneficiari["stato_scheda"] == "attiva"].groupby(col_punto)["n_componenti"].sum().to_dict()

    return Parametri(
        smaltimento_sett=smaltimento,
        capienza=capienza,
        frigo=punti.set_index("id")["frigorifero"].astype(bool).to_dict(),
        persone=persone,
        nomi=punti.set_index("id")["nome"].to_dict(),
        aperture=aperture or APERTURE_DEFAULT,
        calibrato_fino_a=prima_di,
        settimane=settimane,
    )


def prossima_apertura(pid, da, a, aperture=APERTURE_DEFAULT):
    """Primo giorno di apertura del punto tra `da` e `a` (compresi), saltando la chiusura estiva."""
    if a is None or pd.isna(a) or a < da:
        return None
    chiusura = CHIUSURE_ESTIVE.get(pid)
    for d in pd.date_range(da, a, freq="D"):
        if chiusura and d.month == chiusura[0] and chiusura[1] <= d.day <= chiusura[2]:
            continue
        if d.dayofweek in aperture.get(pid, []):
            return d
    return None


# ---------------------------------------------------------------------------
# 2. Motore a regole per un lunedi'
# ---------------------------------------------------------------------------

def suggerisci_settimana(snap: pd.DataFrame, lunedi, par: Parametri, min_kg: float | None = None,
                         assorbimento: str = ASSORBIMENTO_DEFAULT) -> pd.DataFrame:
    """Trasferimenti suggeriti a partire dalla fotografia delle giacenze di un lunedi'.

    snap: righe di giacenza di quel lunedi' (punto_id, categoria_id, kg, scadenza_piu_vicina).
    Restituisce una riga per trasferimento (colonne interne; per il DB usare per_tabella_db).
    """
    if assorbimento not in SOGLIA_KG:
        raise ValueError("assorbimento deve essere 'prudente' o 'ottimistico'")
    min_kg = SOGLIA_KG[assorbimento] if min_kg is None else float(min_kg)
    m = pd.Timestamp(lunedi)
    snap = snap.copy()
    snap["scadenza_dt"] = pd.to_datetime(snap["scadenza_piu_vicina"])
    snap["giorni_a_scadenza"] = (snap["scadenza_dt"] - m).dt.days
    punti = sorted(par.aperture.keys())

    tot_kg_pt = snap.groupby("punto_id")["kg"].sum().to_dict()
    cat_kg_pt = snap.groupby(["punto_id", "categoria_id"])["kg"].sum().to_dict()

    # lotti urgenti; anche quelli che scadono oggi, se la destinazione apre oggi
    mask_f = snap["categoria_id"].isin(CAT_FRESCHI) & snap["giorni_a_scadenza"].between(0, 7)
    mask_s = snap["categoria_id"].isin(CAT_SEMIDEP) & snap["giorni_a_scadenza"].between(0, 14)
    lotti = snap[mask_f | mask_s].sort_values(["giorni_a_scadenza", "kg"], ascending=[True, False])
    spazio = {p: max(0.0, par.capienza.get(p, 0.0) - tot_kg_pt.get(p, 0.0)) for p in punti}

    out = []
    for _, lot in lotti.iterrows():
        orig, cid, kg_lot = lot["punto_id"], int(lot["categoria_id"]), float(lot["kg"])
        gg, scad = int(lot["giorni_a_scadenza"]), lot["scadenza_dt"]
        if kg_lot <= 0:
            continue

        # quanto il punto di origine non riesce a distribuire prima della scadenza
        if prossima_apertura(orig, m, scad, par.aperture) is None:
            eccedenza = kg_lot
        else:
            eccedenza = max(0.0, kg_lot - par.smaltimento_sett.get((orig, cid), 2.0) * (max(1, gg) / 7.0))
        if eccedenza < min_kg:
            continue

        frigo = cid in CAT_FRIGO
        best = None   # (punteggio, destinazione, apertura, kg)
        for dest in punti:
            if dest == orig or (frigo and not par.frigo.get(dest, False)):
                continue
            ap = prossima_apertura(dest, m, scad, par.aperture)
            if ap is None or spazio[dest] < min_kg:
                continue
            assorbe = par.smaltimento_sett.get((dest, cid), 2.0) * (max(1, gg) / 7.0)
            gia = cat_kg_pt.get((dest, cid), 0.0)
            if assorbimento == "prudente":
                deficit = max(0.0, assorbe - gia)
                kg = min(eccedenza, spazio[dest], deficit)
            else:
                deficit = max(0.0, assorbe - gia * 0.5)
                kg = min(eccedenza, spazio[dest], max(min_kg, assorbe * 1.25))
            if kg < min_kg:
                continue
            score = 2.0 * deficit + 0.05 * par.persone.get(dest, 50) - 0.5 * gia
            if best is None or score > best[0]:
                best = (score, dest, ap, round(kg, 1))

        if best is None or best[3] < min_kg:
            continue
        _, dest, ap, kg = best
        spazio[dest] = max(0.0, spazio[dest] - kg)
        cat_kg_pt[(dest, cid)] = cat_kg_pt.get((dest, cid), 0.0) + kg
        out.append({
            "settimana": m, "da_punto_id": orig, "a_punto_id": dest, "categoria_id": cid,
            "prodotto": lot.get("prodotto_originale", None), "kg": kg, "giorni_a_scadenza": gg,
            "scadenza_piu_vicina": scad, "richiede_frigo": frigo, "prossima_apertura_dest": ap,
        })
    return pd.DataFrame(out)


# ---------------------------------------------------------------------------
# 3. Testi e righe per la tabella trasferimento_suggerito
# ---------------------------------------------------------------------------

def _motivo(r, nomi):
    frigo = " (serve borsa termica o mezzo refrigerato)" if r["richiede_frigo"] else ""
    return (f"Eccedenza in scadenza tra {r['giorni_a_scadenza']} gg a {nomi.get(r['da_punto_id'], r['da_punto_id'])}; "
            f"{nomi.get(r['a_punto_id'], r['a_punto_id'])} apre il {r['prossima_apertura_dest']:%d/%m} "
            f"con domanda attiva e spazio disponibile{frigo}.")


def _messaggio(r, nomi):
    tag = "URGENTE" if r["giorni_a_scadenza"] <= 2 else "SALVA-SCADENZE"
    frigo = " [FRESCO - catena del freddo]" if r["richiede_frigo"] else ""
    return (f"[{tag}] Spostare {r['kg']:.1f} kg di {r['prodotto']}{frigo} "
            f"da {nomi.get(r['da_punto_id'], r['da_punto_id'])} a {nomi.get(r['a_punto_id'], r['a_punto_id'])} "
            f"(scadenza {r['scadenza_piu_vicina']:%d/%m/%Y}, apertura utile {r['prossima_apertura_dest']:%d/%m}).")


COLONNE_DB = ["settimana", "da_punto_id", "a_punto_id", "categoria_id", "kg", "scadenza_piu_vicina",
              "motivo", "messaggio_volontari", "volontari_suggeriti", "stato", "modello", "versione"]


def per_tabella_db(tdf: pd.DataFrame, par: Parametri, nomi_categoria: dict | None = None) -> pd.DataFrame:
    """Righe pronte per trasferimento_suggerito (l'id e generata_il li mette il DB)."""
    if tdf.empty:
        return pd.DataFrame(columns=COLONNE_DB)
    df = tdf.copy()
    if nomi_categoria:
        df["prodotto"] = df["categoria_id"].map(nomi_categoria).fillna(df["prodotto"])
    df["prodotto"] = df["prodotto"].fillna("categoria " + df["categoria_id"].astype(str))
    df["motivo"] = df.apply(_motivo, axis=1, nomi=par.nomi)
    df["messaggio_volontari"] = df.apply(_messaggio, axis=1, nomi=par.nomi)
    df["volontari_suggeriti"] = [[] for _ in range(len(df))]   # li sceglie l'operatore
    df["stato"], df["modello"], df["versione"] = "suggerito", MODELLO, VERSIONE
    df["settimana"] = pd.to_datetime(df["settimana"]).dt.date
    df["scadenza_piu_vicina"] = pd.to_datetime(df["scadenza_piu_vicina"]).dt.date
    # prima i piu' urgenti, poi i piu' pesanti
    df = df.sort_values(["giorni_a_scadenza", "kg"], ascending=[True, False])
    return df[COLONNE_DB].reset_index(drop=True)


# ---------------------------------------------------------------------------
# 4. Punto di ingresso per il backend
# ---------------------------------------------------------------------------

def esegui(giacenze, scarti, donazioni, righe_donazione, punti, beneficiari, lunedi,
           assorbimento: str = ASSORBIMENTO_DEFAULT, min_kg: float | None = None,
           punto_apertura: pd.DataFrame | None = None, nomi_categoria: dict | None = None) -> pd.DataFrame:
    """Calibra sui dati prima di `lunedi`, prende le giacenze di quel lunedi' e restituisce le righe per il DB."""
    lunedi = pd.Timestamp(lunedi)
    if lunedi.dayofweek != 0:
        raise ValueError(f"{lunedi.date()} non e' un lunedi': le giacenze si rilevano il lunedi'")
    aperture = aperture_da_db(punto_apertura) if punto_apertura is not None else None
    par = calibra(giacenze, scarti, donazioni, righe_donazione, punti, beneficiari, lunedi, aperture=aperture)
    giac = _date(giacenze, "data_rilevazione")
    snap = giac[giac["data_rilevazione"] == lunedi]
    if snap.empty:
        raise ValueError(f"Nessuna giacenza caricata per il {lunedi.date()}")
    tdf = suggerisci_settimana(snap, lunedi, par, min_kg=min_kg, assorbimento=assorbimento)
    return per_tabella_db(tdf, par, nomi_categoria)
