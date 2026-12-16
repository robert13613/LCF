"""Distribuzioni stimate dal bilancio di magazzino (W4-15, Fabio) -> solidale.distribuzione.

La fonte non registra quanto cibo esce verso le famiglie: lo si stima, per punto, categoria e settimana, come
    giacenza del lunedì + donato nella settimana − scartato nella settimana − giacenza del lunedì dopo,
con fonte = 'stimata_bilancio'. Da qui /api/impatto calcola kg distribuiti e pasti equivalenti.
Si può rilanciare: cancella e riscrive solo le righe 'stimata_bilancio'.

Uso, dalla cartella backend/:  python -m modelli.distribuzioni_bilancio
Lanciato anche da `python -m modelli.demo prepara`.
"""
from __future__ import annotations

import logging
import numpy as np
import pandas as pd
from psycopg2.extras import execute_values
from sqlalchemy import text
from sqlalchemy.engine import Engine

log = logging.getLogger("distribuzioni_bilancio")


def calcola_distribuzioni(
    giacenze: pd.DataFrame,
    donazione: pd.DataFrame,
    donazione_riga: pd.DataFrame,
    scarti: pd.DataFrame,
) -> pd.DataFrame:
    g = giacenze.copy()
    g["lunedi"] = pd.to_datetime(g["data_rilevazione"])
    g = g.groupby(["punto_id", "categoria_id", "lunedi"], as_index=False)["kg"].sum()
    g = g.sort_values(["punto_id", "categoria_id", "lunedi"]).reset_index(drop=True)

    g["lunedi_succ"] = g.groupby(["punto_id", "categoria_id"])["lunedi"].shift(-1)
    g["giacenza_fine"] = g.groupby(["punto_id", "categoria_id"])["kg"].shift(-1)
    g = g[(g["lunedi_succ"] - g["lunedi"]).dt.days == 7].copy()
    g = g.rename(columns={"kg": "giacenza_inizio"})

    don = donazione.merge(donazione_riga, left_on="id", right_on="donazione_id")
    don["lunedi"] = pd.to_datetime(don["data"]).dt.to_period("W-SUN").dt.start_time
    don_sett = (
        don.groupby(["punto_id", "categoria_id", "lunedi"], as_index=False)["kg"]
        .sum()
        .rename(columns={"kg": "donato"})
    )

    sc = scarti.copy()
    sc["lunedi"] = pd.to_datetime(sc["data"]).dt.to_period("W-SUN").dt.start_time
    sc_sett = (
        sc.groupby(["punto_id", "categoria_id", "lunedi"], as_index=False)["kg"]
        .sum()
        .rename(columns={"kg": "scartato"})
    )

    df = (
        g.merge(don_sett, on=["punto_id", "categoria_id", "lunedi"], how="left")
        .merge(sc_sett, on=["punto_id", "categoria_id", "lunedi"], how="left")
    )
    df["donato"] = df["donato"].fillna(0.0)
    df["scartato"] = df["scartato"].fillna(0.0)

    df["bilancio"] = df["giacenza_inizio"] + df["donato"] - df["scartato"] - df["giacenza_fine"]

    # Le giacenze del lunedì sono rilevazioni a mano e oscillano: nel ~27% delle righe punto-categoria il
    # bilancio esce negativo. Azzerare i negativi categoria per categoria somma solo il rumore verso l'alto
    # (+29% sul totale rispetto a donato − scartato − variazione delle giacenze). Si azzera invece il totale
    # del punto nella settimana e lo si ripartisce sulle categorie con bilancio positivo, in proporzione.
    positivo = df["bilancio"].clip(lower=0.0)
    chiave = [df["punto_id"], df["lunedi"]]
    totale_punto = df["bilancio"].groupby(chiave).transform("sum").clip(lower=0.0)
    somma_positivi = positivo.groupby(chiave).transform("sum")
    quota = np.where(somma_positivi > 0, positivo / somma_positivi.where(somma_positivi > 0, 1.0), 0.0)
    df["kg"] = np.round(quota * totale_punto, 2)
    df = df[df["kg"] > 0]
    df["periodo_inizio"] = df["lunedi"].dt.date
    df["periodo_fine"] = (df["lunedi"] + pd.Timedelta(days=6)).dt.date

    return df[["punto_id", "categoria_id", "periodo_inizio", "periodo_fine", "kg"]]


def aggiorna_distribuzioni(engine: Engine) -> int:
    print("1/3 Lettura giacenze, donazioni e scarti dal database...", flush=True)
    with engine.connect() as conn:
        giacenze = pd.DataFrame(
            conn.execute(text("SELECT data_rilevazione, punto_id, categoria_id, kg::float AS kg FROM solidale.giacenza")).mappings().all(),
            columns=["data_rilevazione", "punto_id", "categoria_id", "kg"],
        )
        donazione = pd.DataFrame(
            conn.execute(text("SELECT id, data, punto_id FROM solidale.donazione")).mappings().all(),
            columns=["id", "data", "punto_id"],
        )
        donazione_riga = pd.DataFrame(
            conn.execute(text("SELECT donazione_id, categoria_id, kg::float AS kg FROM solidale.donazione_riga")).mappings().all(),
            columns=["donazione_id", "categoria_id", "kg"],
        )
        scarti = pd.DataFrame(
            conn.execute(text("SELECT data, punto_id, categoria_id, kg::float AS kg FROM solidale.scarto")).mappings().all(),
            columns=["data", "punto_id", "categoria_id", "kg"],
        )

    print("2/3 Calcolo bilancio settimanale...", flush=True)
    ris = calcola_distribuzioni(giacenze, donazione, donazione_riga, scarti)
    tuple_righe = [
        (r.punto_id, r.categoria_id, None, r.periodo_inizio, r.periodo_fine, float(r.kg))
        for r in ris.itertuples(index=False)
    ]

    print(f"3/3 Scrittura {len(tuple_righe)} righe su solidale.distribuzione...", flush=True)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM solidale.distribuzione WHERE fonte = 'stimata_bilancio'"))
        if tuple_righe:
            raw_cur = conn.connection.cursor()
            execute_values(
                raw_cur,
                """
                INSERT INTO solidale.distribuzione
                    (punto_id, categoria_id, beneficiario_id, periodo_inizio, periodo_fine, kg, fonte)
                VALUES %s
                """,
                tuple_righe,
                template="(%s, %s, %s, %s, %s, %s, CAST('stimata_bilancio' AS solidale.fonte_distribuzione))",
                page_size=2000,
            )

    log.info("Scritte %d righe in solidale.distribuzione (totale %.1f kg)", len(tuple_righe), ris["kg"].sum() if len(ris) else 0.0)
    return len(tuple_righe)


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    from CollegamentoDB.collegamentoDB import db
    n = aggiorna_distribuzioni(db.engine)
    print(f"Righe scritte in solidale.distribuzione: {n}", flush=True)


if __name__ == "__main__":
    main()