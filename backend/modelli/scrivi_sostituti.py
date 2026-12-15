"""Sostituti per le assegnazioni della settimana: calcola i suggerimenti e li scrive in solidale.sostituto_suggerito.

Passo della pipeline dei modelli (W4-18), lanciato dal passo settimanale dopo "Chi attivare".
Letto da GET /api/assegnazioni/{id}/sostituti: quando un volontario segna "Non ci sarò",
l'operatore trova già pronta la lista di chi può prendere il suo posto.

Per ogni assegnazione dei turni della settimana:
  - usa sostituti.sostituti_per_assegnazione() con le statistiche dei soli turni PRIMA del lunedì (niente futuro);
  - propone al massimo n volontari attivi, mai chi è già impegnato nella stessa data e fascia;
  - sostituisce i suggerimenti già scritti per quelle assegnazioni (si può rilanciare).

Uso da riga di comando, dalla cartella backend/ (database del .env di CollegamentoDB):
    python -m modelli.scrivi_sostituti --settimana 2026-07-13
Uso da codice:
    from modelli.scrivi_sostituti import aggiorna_sostituti
    righe_scritte = aggiorna_sostituti(engine, date(2026, 7, 13))
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

try:
    from modelli import sostituti
    from modelli.scrivi_rinforzi import QUERY_ASSEGNAZIONI, _maiuscola
except ImportError:  # lanciato dalla cartella modelli/
    import sostituti
    from scrivi_rinforzi import QUERY_ASSEGNAZIONI, _maiuscola


def calcola_sostituti(da_coprire: pd.DataFrame, assegnazioni: pd.DataFrame, volontari: pd.DataFrame,
                      lunedi: date, n: int = 3) -> pd.DataFrame:
    """Righe per solidale.sostituto_suggerito (assegnazione_id, volontario_id, posizione, punteggio, motivi, ...).

    da_coprire: le assegnazioni della settimana, nel formato di sostituti.COLONNE_TURNI
    assegnazioni: storico + pianificate nello stesso formato
    volontari: id, punto_preferito_id, attivo
    """
    colonne = ["assegnazione_id", "volontario_id", "posizione", "punteggio", "motivi", "modello", "versione"]
    if da_coprire.empty:
        return pd.DataFrame(columns=colonne)
    attivi = volontari.loc[volontari["attivo"], "id"].tolist()
    preferito = volontari.set_index("id")["punto_preferito_id"].dropna().to_dict()
    top = sostituti.sostituti_per_assegnazione(da_coprire, assegnazioni, oggi=lunedi, volontari=attivi,
                                               punto_preferito=preferito, n=n)
    if top.empty:
        return pd.DataFrame(columns=colonne)
    top = top.assign(posizione=top["posizione"].astype(int),
                     punteggio=top["punteggio"].astype(float).clip(0, 1).round(3),
                     motivi=top["motivi"].apply(lambda ms: [_maiuscola(m) for m in ms]))
    return top[colonne]


def aggiorna_sostituti(engine: Engine, lunedi: date, n: int = 3) -> int:
    """Calcola e scrive i sostituti delle assegnazioni della settimana che inizia `lunedi`.

    Restituisce il numero di righe scritte. Tutto in una transazione.
    """
    if lunedi.weekday() != 0:
        raise ValueError(f"{lunedi} non è un lunedì")
    with engine.begin() as conn:
        assegnazioni = pd.DataFrame(conn.execute(text(QUERY_ASSEGNAZIONI)).mappings().all(),
                                    columns=sostituti.COLONNE_TURNI)
        volontari = pd.DataFrame(conn.execute(text(
            "SELECT id, punto_preferito_id, attivo FROM solidale.volontario")).mappings().all(),
            columns=["id", "punto_preferito_id", "attivo"])
        date_ass = pd.to_datetime(assegnazioni["data"])
        settimana = assegnazioni[(date_ass >= pd.Timestamp(lunedi))
                                 & (date_ass <= pd.Timestamp(lunedi + timedelta(days=6)))]
        righe = calcola_sostituti(settimana, assegnazioni, volontari, lunedi, n=n)

        conn.execute(text("DELETE FROM solidale.sostituto_suggerito WHERE assegnazione_id = ANY(:ids)"),
                     {"ids": settimana["id"].tolist()})
        if not righe.empty:
            conn.execute(text("""
                INSERT INTO solidale.sostituto_suggerito
                    (assegnazione_id, volontario_id, posizione, punteggio, motivi, modello, versione)
                VALUES (:assegnazione_id, :volontario_id, :posizione, :punteggio, :motivi, :modello, :versione)
            """), righe.to_dict("records"))
    return len(righe)


def main():
    parser = argparse.ArgumentParser(description="Scrive i sostituti per le assegnazioni di una settimana.")
    parser.add_argument("--settimana", required=True, help="Lunedì della settimana (AAAA-MM-GG)")
    parser.add_argument("-n", type=int, default=3, help="Sostituti suggeriti per assegnazione (1-5)")
    args = parser.parse_args()
    from CollegamentoDB.collegamentoDB import db
    scritte = aggiorna_sostituti(db.engine, date.fromisoformat(args.settimana), n=args.n)
    print(f"Settimana {args.settimana}: {scritte} suggerimenti scritti in solidale.sostituto_suggerito")


if __name__ == "__main__":
    main()
