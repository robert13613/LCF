"""Chi attivare per i turni da rinforzare: calcola i suggerimenti e li scrive in solidale.rinforzo_suggerito.

Passo della pipeline dei modelli (W4-04), da lanciare DOPO che il modello dei turni ha scritto
solidale.rischio_turno per la settimana. Letto da GET /api/turni/{turno_id}/rinforzi e GET /api/miei-turni
(contratto v0.2.3).

Per ogni turno della settimana con da_rinforzare = true:
  - usa sostituti.rinforzi_per_turno() con le statistiche dei soli turni PRIMA del lunedì (niente futuro);
  - propone al massimo n volontari attivi, mai chi è già impegnato nella stessa data e fascia;
  - sostituisce i suggerimenti già scritti per quei turni (si può rilanciare).

Uso da riga di comando, dalla cartella backend/ (database del .env di CollegamentoDB):
    python -m modelli.scrivi_rinforzi --settimana 2026-07-13
Uso da codice:
    from modelli.scrivi_rinforzi import aggiorna_rinforzi
    righe_scritte = aggiorna_rinforzi(engine, date(2026, 7, 13))
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

try:
    from modelli import sostituti
except ImportError:  # lanciato dalla cartella modelli/
    import sostituti

QUERY_ASSEGNAZIONI = """
    SELECT a.id, t.data, t.punto_id, t.fascia::text AS fascia, a.volontario_id,
           a.ore_effettive, a.stato::text AS stato, a.sostituto_id
    FROM solidale.assegnazione a JOIN solidale.turno t ON t.id = a.turno_id
"""

QUERY_DA_RINFORZARE = """
    SELECT t.id AS turno_id, t.punto_id, t.data, t.fascia::text AS fascia
    FROM solidale.turno t JOIN solidale.rischio_turno rt ON rt.turno_id = t.id
    WHERE rt.da_rinforzare AND t.data BETWEEN :dal AND :al
    ORDER BY t.data, t.fascia, t.punto_id
"""


def _maiuscola(frase: str) -> str:
    return frase[:1].upper() + frase[1:] if frase else frase


def calcola_rinforzi(turni_da_rinforzare: pd.DataFrame, assegnazioni: pd.DataFrame, volontari: pd.DataFrame,
                     lunedi: date, n: int = 3) -> pd.DataFrame:
    """Righe per solidale.rinforzo_suggerito (turno_id, volontario_id, posizione, punteggio, motivi, modello, versione).

    turni_da_rinforzare: turno_id, punto_id, data, fascia
    assegnazioni: storico + pianificate nel formato di sostituti.COLONNE_TURNI
    volontari: id, punto_preferito_id, attivo
    """
    attivi = volontari.loc[volontari["attivo"], "id"].tolist()
    preferito = volontari.set_index("id")["punto_preferito_id"].dropna().to_dict()
    righe = []
    for t in turni_da_rinforzare.itertuples(index=False):
        top = sostituti.rinforzi_per_turno(t.punto_id, t.data, t.fascia, assegnazioni, oggi=lunedi,
                                           volontari=attivi, punto_preferito=preferito, n=n)
        for r in top.itertuples(index=False):
            righe.append({"turno_id": int(t.turno_id), "volontario_id": r.volontario_id,
                          "posizione": int(r.posizione), "punteggio": round(float(r.punteggio), 3),
                          "motivi": [_maiuscola(m) for m in r.motivi], "modello": r.modello, "versione": r.versione})
    return pd.DataFrame(righe, columns=["turno_id", "volontario_id", "posizione", "punteggio", "motivi",
                                        "modello", "versione"])


def aggiorna_rinforzi(engine: Engine, lunedi: date, n: int = 3) -> int:
    """Calcola e scrive i rinforzi dei turni da rinforzare della settimana che inizia `lunedi`.

    Restituisce il numero di righe scritte. Tutto in una transazione.
    """
    if lunedi.weekday() != 0:
        raise ValueError(f"{lunedi} non è un lunedì")
    with engine.begin() as conn:
        da_rinforzare = pd.DataFrame(conn.execute(text(QUERY_DA_RINFORZARE),
                                                  {"dal": lunedi, "al": lunedi + timedelta(days=6)}).mappings().all(),
                                     columns=["turno_id", "punto_id", "data", "fascia"])
        if da_rinforzare.empty:
            return 0
        assegnazioni = pd.DataFrame(conn.execute(text(QUERY_ASSEGNAZIONI)).mappings().all(),
                                    columns=sostituti.COLONNE_TURNI)
        volontari = pd.DataFrame(conn.execute(text(
            "SELECT id, punto_preferito_id, attivo FROM solidale.volontario")).mappings().all(),
            columns=["id", "punto_preferito_id", "attivo"])
        righe = calcola_rinforzi(da_rinforzare, assegnazioni, volontari, lunedi, n=n)

        conn.execute(text("DELETE FROM solidale.rinforzo_suggerito WHERE turno_id = ANY(:ids)"),
                     {"ids": da_rinforzare["turno_id"].astype(int).tolist()})
        if not righe.empty:
            conn.execute(text("""
                INSERT INTO solidale.rinforzo_suggerito
                    (turno_id, volontario_id, posizione, punteggio, motivi, modello, versione)
                VALUES (:turno_id, :volontario_id, :posizione, :punteggio, :motivi, :modello, :versione)
            """), righe.to_dict("records"))
    return len(righe)


def main():
    parser = argparse.ArgumentParser(description="Scrive Chi attivare per i turni da rinforzare di una settimana.")
    parser.add_argument("--settimana", required=True, help="Lunedì della settimana (AAAA-MM-GG)")
    parser.add_argument("-n", type=int, default=3, help="Volontari suggeriti per turno (1-5)")
    args = parser.parse_args()
    from CollegamentoDB.collegamentoDB import db
    scritte = aggiorna_rinforzi(db.engine, date.fromisoformat(args.settimana), n=args.n)
    print(f"Settimana {args.settimana}: {scritte} suggerimenti scritti in solidale.rinforzo_suggerito")


if __name__ == "__main__":
    main()
