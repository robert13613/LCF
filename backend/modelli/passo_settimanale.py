"""Passo settimanale dei modelli (W4-04): legge il database, calcola e scrive i risultati per un lunedì.

Ordine dei passi (tutti con i soli dati PRIMA del lunedì, quindi senza vedere il futuro):
  1. previsione degli arrivi (Ridge S)            -> solidale.previsione (target donato_kg, una riga per punto)
  2. rischio dei turni della settimana (logistica) -> solidale.rischio_turno (da_rinforzare >= soglia_rischio_alto)
  3. Chi attivare per i turni da rinforzare        -> solidale.rinforzo_suggerito (scrivi_rinforzi.py)
     Sostituti per ogni assegnazione della settimana -> solidale.sostituto_suggerito (scrivi_sostituti.py)
  4. Salva-scadenze sulle giacenze del lunedì      -> solidale.trasferimento_suggerito (salva_scadenze.py)
  5. valore_reale delle previsioni delle settimane già concluse (serve all'intervallo e alle metriche)

I modelli vengono riaddestrati ogni volta sullo storico precedente al lunedì (pochi secondi): così il passo
è onesto anche su una settimana passata. Con --modelli-salvati usa invece i .joblib di addestra.py
(addestrati su tutto lo storico: da usare solo per la settimana successiva all'ultimo dato).
Si può rilanciare: sostituisce i risultati della stessa settimana.

Uso dalla cartella backend/ (database del .env di CollegamentoDB):
    python -m modelli.passo_settimanale --settimana 2026-07-13
Uso da codice:
    from modelli.passo_settimanale import esegui_settimana
    esegui_settimana(engine, date(2026, 7, 13))
"""
from __future__ import annotations

import argparse
import logging
from datetime import date, timedelta

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import GridSearchCV, TimeSeriesSplit
from sqlalchemy import text
from sqlalchemy.engine import Engine

from modelli import salva_scadenze, scrivi_rinforzi, scrivi_sostituti
from modelli.addestra import DIR_MODELLI, costruisci_pipeline_arrivi, costruisci_pipeline_turni
from modelli.features import (VARIABILI_ARRIVI, VARIABILI_TURNI, costruisci_variabili_arrivi,
                              costruisci_variabili_turni)

log = logging.getLogger("passo_settimanale")

MODELLO_ARRIVI, VERSIONE_ARRIVI = "ridge_s", "1.0"


# ---------------------------------------------------------------------------
# Lettura dal database
# ---------------------------------------------------------------------------
def _df(conn, sql: str, colonne: list[str], **par) -> pd.DataFrame:
    return pd.DataFrame(conn.execute(text(sql), par).mappings().all(), columns=colonne)


def leggi_dati(conn) -> dict[str, pd.DataFrame]:
    return {
        "donazione": _df(conn, "SELECT id, data, punto_id FROM solidale.donazione", ["id", "data", "punto_id"]),
        "donazione_riga": _df(conn, "SELECT donazione_id, categoria_id, kg::float AS kg FROM solidale.donazione_riga",
                              ["donazione_id", "categoria_id", "kg"]),
        "assegnazioni": _df(conn, """
            SELECT a.id, t.id AS turno_id, t.data, t.punto_id, t.fascia::text AS fascia, a.volontario_id,
                   a.ore_effettive::float AS ore_effettive, a.stato::text AS stato, a.sostituto_id
            FROM solidale.assegnazione a JOIN solidale.turno t ON t.id = a.turno_id""",
            ["id", "turno_id", "data", "punto_id", "fascia", "volontario_id", "ore_effettive", "stato", "sostituto_id"]),
        "turni": _df(conn, "SELECT id AS turno_id, data, punto_id, fascia::text AS fascia FROM solidale.turno",
                     ["turno_id", "data", "punto_id", "fascia"]),
        "giacenze": _df(conn, """SELECT data_rilevazione, punto_id, categoria_id, kg::float AS kg, scadenza_piu_vicina
                                 FROM solidale.giacenza""",
                        ["data_rilevazione", "punto_id", "categoria_id", "kg", "scadenza_piu_vicina"]),
        "scarti": _df(conn, "SELECT data, punto_id, categoria_id, kg::float AS kg, causale::text AS causale FROM solidale.scarto",
                      ["data", "punto_id", "categoria_id", "kg", "causale"]),
        "punti": _df(conn, "SELECT id, nome, capienza_kg::float AS capienza_kg, frigorifero FROM solidale.punto_ritiro",
                     ["id", "nome", "capienza_kg", "frigorifero"]),
        "punto_apertura": _df(conn, "SELECT punto_id, giorno_settimana, ora_apertura, ora_chiusura FROM solidale.punto_apertura",
                              ["punto_id", "giorno_settimana", "ora_apertura", "ora_chiusura"]),
        "beneficiari": _df(conn, """SELECT punto_riferimento_id, n_componenti, stato_scheda::text AS stato_scheda
                                    FROM solidale.beneficiario""",
                           ["punto_riferimento_id", "n_componenti", "stato_scheda"]),
        "categorie": _df(conn, "SELECT id, nome FROM solidale.categoria_prodotto", ["id", "nome"]),
    }


def _soglia_alta(conn) -> float:
    v = conn.execute(text("SELECT valore FROM solidale.parametro WHERE chiave = 'soglia_rischio_alto'")).scalar()
    return float(v) if v is not None else 0.35


# ---------------------------------------------------------------------------
# 1. Previsione degli arrivi
# ---------------------------------------------------------------------------
def prevedi_arrivi(donazione: pd.DataFrame, donazione_riga: pd.DataFrame, lunedi: pd.Timestamp,
                   modelli_salvati: bool = False) -> pd.DataFrame:
    """kg previsti per punto nella settimana di `lunedi`, con intervallo 10–90% (media 4 settimane × rapporti)."""
    don = donazione[pd.to_datetime(donazione["data"]) < lunedi]
    righe = donazione_riga[donazione_riga["donazione_id"].isin(don["id"])]
    if modelli_salvati:
        art = joblib.load(DIR_MODELLI / "modello_arrivi.joblib")
        modello, q10, q90 = art["modello"], art["q10"], art["q90"]
    else:
        storico = costruisci_variabili_arrivi(don, righe)
        modello = costruisci_pipeline_arrivi().fit(storico[VARIABILI_ARRIVI], storico["donati"])
        validi = storico[storico["media4"] > 0]
        rapporti = validi["donati"] / validi["media4"]
        q10, q90 = float(rapporti.quantile(0.10)), float(rapporti.quantile(0.90))
    feat = costruisci_variabili_arrivi(don, righe, settimana_target=lunedi)
    kg = np.clip(modello.predict(feat[VARIABILI_ARRIVI]), 0.0, None)
    base = feat["media4"].where(feat["media4"] > 0, kg)
    basso = np.minimum(np.clip(base * q10, 0.0, None), kg)
    alto = np.maximum(np.clip(base * q90, basso, None), kg)
    return pd.DataFrame({"punto_id": feat["punto_id"], "kg_previsti": np.round(kg, 1),
                         "intervallo_basso": np.round(basso, 1), "intervallo_alto": np.round(alto, 1)})


# ---------------------------------------------------------------------------
# 2. Rischio dei turni
# ---------------------------------------------------------------------------
def prevedi_turni(assegnazioni: pd.DataFrame, turni: pd.DataFrame, lunedi: pd.Timestamp, soglia_alta: float,
                  modelli_salvati: bool = False) -> pd.DataFrame:
    """Probabilità che il turno abbia almeno un'assenza, per i turni della settimana di `lunedi`."""
    ass = assegnazioni.assign(data=pd.to_datetime(assegnazioni["data"]))
    fine = lunedi + pd.Timedelta(days=6)
    storiche = ass[ass["data"] < lunedi]
    future = ass[(ass["data"] >= lunedi) & (ass["data"] <= fine)]
    if future.empty:
        return pd.DataFrame(columns=["turno_id", "probabilita", "da_rinforzare"])
    if modelli_salvati:
        modello = joblib.load(DIR_MODELLI / "modello_turni.joblib")["modello"]
    else:
        storico = costruisci_variabili_turni(storiche)
        ricerca = GridSearchCV(costruisci_pipeline_turni(), {"m__C": [0.1, 1, 10]}, cv=TimeSeriesSplit(n_splits=3),
                               scoring="average_precision", n_jobs=-1)
        modello = ricerca.fit(storico[VARIABILI_TURNI], storico["assenza"]).best_estimator_
    feat = costruisci_variabili_turni(storiche, future)
    feat["probabilita"] = np.round(modello.predict_proba(feat[VARIABILI_TURNI])[:, 1], 3)
    # le variabili sono per punto + data + fascia: si riportano al turno del database
    t = turni.assign(data=pd.to_datetime(turni["data"]),
                     fascia_tipo=turni["fascia"].str.split().str[0].str.capitalize())
    out = feat.merge(t[["turno_id", "punto_id", "data", "fascia_tipo"]], on=["punto_id", "data", "fascia_tipo"])
    out["da_rinforzare"] = out["probabilita"] >= soglia_alta
    return out[["turno_id", "probabilita", "da_rinforzare"]]


# ---------------------------------------------------------------------------
# Scrittura e orchestrazione
# ---------------------------------------------------------------------------
def esegui_settimana(engine: Engine, lunedi: date, modelli_salvati: bool = False, n_rinforzi: int = 3) -> dict:
    """Esegue i 5 passi per la settimana che inizia `lunedi` e restituisce quante righe ha scritto ciascuno."""
    if lunedi.weekday() != 0:
        raise ValueError(f"{lunedi} non è un lunedì")
    lun = pd.Timestamp(lunedi)
    fine = lunedi + timedelta(days=6)
    esito = {}
    with engine.connect() as conn:
        dati = leggi_dati(conn)
        soglia = _soglia_alta(conn)

    # 1. arrivi
    arrivi = prevedi_arrivi(dati["donazione"], dati["donazione_riga"], lun, modelli_salvati)
    with engine.begin() as conn:
        for r in arrivi.itertuples(index=False):
            conn.execute(text("""
                INSERT INTO solidale.previsione (target, punto_id, categoria_id, periodo_inizio, periodo_fine,
                    valore_previsto, intervallo_basso, intervallo_alto, modello, versione)
                VALUES ('donato_kg', :p, NULL, :ini, :fine, :kg, :lo, :hi, :mod, :ver)
                ON CONFLICT (target, punto_id, categoria_id, periodo_inizio, modello, versione) DO UPDATE
                SET valore_previsto = EXCLUDED.valore_previsto, intervallo_basso = EXCLUDED.intervallo_basso,
                    intervallo_alto = EXCLUDED.intervallo_alto, periodo_fine = EXCLUDED.periodo_fine,
                    generata_il = now()
            """), {"p": r.punto_id, "ini": lunedi, "fine": fine, "kg": float(r.kg_previsti),
                   "lo": float(r.intervallo_basso), "hi": float(r.intervallo_alto),
                   "mod": MODELLO_ARRIVI, "ver": VERSIONE_ARRIVI})
    esito["previsione"] = len(arrivi)

    # 2. turni
    rischio = prevedi_turni(dati["assegnazioni"], dati["turni"], lun, soglia, modelli_salvati)
    with engine.begin() as conn:
        for r in rischio.itertuples(index=False):
            conn.execute(text("""
                INSERT INTO solidale.rischio_turno (turno_id, probabilita, da_rinforzare)
                VALUES (:t, :p, :d)
                ON CONFLICT (turno_id) DO UPDATE
                SET probabilita = EXCLUDED.probabilita, da_rinforzare = EXCLUDED.da_rinforzare
            """), {"t": int(r.turno_id), "p": float(r.probabilita), "d": bool(r.da_rinforzare)})
    esito["rischio_turno"] = len(rischio)
    esito["da_rinforzare"] = int(rischio["da_rinforzare"].sum()) if len(rischio) else 0

    # 3. Chi attivare
    esito["rinforzo_suggerito"] = scrivi_rinforzi.aggiorna_rinforzi(engine, lunedi, n=n_rinforzi)

    # 3b. Sostituti per ogni assegnazione della settimana (letti quando un volontario segna "Non ci sarò")
    esito["sostituto_suggerito"] = scrivi_sostituti.aggiorna_sostituti(engine, lunedi, n=5)  # 5 scritti, l'API ne mostra 3 liberi

    # 4. Salva-scadenze (solo se le giacenze del lunedì sono state caricate)
    giac = dati["giacenze"]
    if (pd.to_datetime(giac["data_rilevazione"]) == lun).any():
        trasf = salva_scadenze.esegui(dati["giacenze"], dati["scarti"], dati["donazione"], dati["donazione_riga"],
                                      dati["punti"], dati["beneficiari"], lun,
                                      punto_apertura=dati["punto_apertura"] if len(dati["punto_apertura"]) else None,
                                      nomi_categoria=dati["categorie"].set_index("id")["nome"].to_dict())
        with engine.begin() as conn:
            # i trasferimenti già gestiti dagli operatori (avvisato, fatto, ignorato) restano
            conn.execute(text("DELETE FROM solidale.trasferimento_suggerito WHERE settimana = :s AND stato = 'suggerito'"),
                         {"s": lunedi})
            if not trasf.empty:
                righe = trasf.assign(kg=trasf["kg"].astype(float).round(2)).to_dict("records")
                conn.execute(text("""
                    INSERT INTO solidale.trasferimento_suggerito (settimana, da_punto_id, a_punto_id, categoria_id, kg,
                        scadenza_piu_vicina, motivo, messaggio_volontari, volontari_suggeriti, stato, modello, versione)
                    VALUES (:settimana, :da_punto_id, :a_punto_id, :categoria_id, :kg, :scadenza_piu_vicina, :motivo,
                            :messaggio_volontari, :volontari_suggeriti, CAST(:stato AS solidale.stato_trasferimento),
                            :modello, :versione)
                """), righe)
        esito["trasferimento_suggerito"] = len(trasf)
    else:
        log.warning("Nessuna giacenza per il %s: Salva-scadenze saltato", lunedi)
        esito["trasferimento_suggerito"] = None

    # 5. valore reale delle settimane concluse (kg donati effettivi)
    with engine.begin() as conn:
        esito["valore_reale_aggiornati"] = conn.execute(text("""
            UPDATE solidale.previsione p SET valore_reale = r.kg
            FROM (SELECT d.punto_id, date_trunc('week', d.data)::date AS sett, sum(dr.kg) AS kg
                  FROM solidale.donazione d JOIN solidale.donazione_riga dr ON dr.donazione_id = d.id
                  WHERE d.data < :lun GROUP BY 1, 2) r
            WHERE p.target = 'donato_kg' AND p.categoria_id IS NULL AND p.punto_id = r.punto_id
              AND p.periodo_inizio = r.sett AND p.periodo_fine < :lun
              AND p.valore_reale IS DISTINCT FROM r.kg
        """), {"lun": lunedi}).rowcount
    return esito


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Passo settimanale dei modelli: scrive i risultati per un lunedì.")
    parser.add_argument("--settimana", required=True, help="Lunedì della settimana (AAAA-MM-GG)")
    parser.add_argument("--modelli-salvati", action="store_true",
                        help="Usa i .joblib invece di riaddestrare (solo per la settimana dopo l'ultimo dato)")
    args = parser.parse_args()
    from CollegamentoDB.collegamentoDB import db
    esito = esegui_settimana(db.engine, date.fromisoformat(args.settimana), modelli_salvati=args.modelli_salvati)
    for passo, righe in esito.items():
        print(f"{passo:26s} {righe}")


if __name__ == "__main__":
    main()
