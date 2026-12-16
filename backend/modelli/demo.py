"""Preparazione, azzeramento e ripristino del database per la demo (W4-17, W4-20).

Perché serve
------------
La demo "vive" una settimana passata (es. lunedì 13/07/2026, con DATA_RIFERIMENTO nel .env del backend).
Nel database però i turni di quella settimana e dei giorni dopo hanno già l'esito reale (coperto, scoperto,
sostituito): l'app mostrerebbe chi sarà assente prima che succeda, e "Non ci sarò" verrebbe rifiutato su un
turno che risulta già scoperto. Inoltre ogni giro di prova lascia nel database le azioni fatte in diretta.

Comandi (dalla cartella backend/, database del .env di CollegamentoDB):
    python -m modelli.demo prepara --settimana 2026-07-13
        salva l'esito reale delle assegnazioni da quel lunedì in poi nello schema `demo`, le rimette
        'pianificato' (come sarebbero davvero quel lunedì mattina), lancia il passo settimanale e stima le
        distribuzioni dal bilancio di magazzino (pasti di Impatto).
    python -m modelli.demo azzera
        dopo un giro di prova: toglie quello che è stato fatto in diretta (Ci sono, Non ci sarò,
        sostituzioni, segnalazioni, donazioni e cambi di stato, trasferimenti gestiti) e rilancia il passo
        settimanale. La demo riparte dallo stesso punto.
    python -m modelli.demo ripristina
        dopo la demo: azzera, rimette l'esito reale delle assegnazioni e cancella lo schema `demo`.
        Il database torna com'era prima di `prepara`.
    python -m modelli.demo stato
        dice se il database è preparato per la demo, per quale settimana e da quando.

Tocca solo: solidale.assegnazione (stato, ore_effettive, sostituto_id; righe create dall'app),
solidale.segnalazione, solidale.donazione / donazione_riga / stato_donazione create o cambiate dopo
`prepara`, solidale.trasferimento_suggerito della settimana. Lo storico prima del lunedì non viene toccato,
quindi modelli e backtest non cambiano.
"""
from __future__ import annotations

import argparse
import logging
from datetime import date

from sqlalchemy import text
from sqlalchemy.engine import Engine

try:
    from modelli.distribuzioni_bilancio import aggiorna_distribuzioni
    from modelli.passo_settimanale import esegui_settimana
except ImportError:  # lanciato dalla cartella modelli/
    from distribuzioni_bilancio import aggiorna_distribuzioni
    from passo_settimanale import esegui_settimana

log = logging.getLogger(__name__)

# Le assegnazioni create dall'app usano la sequenza assegnazione_app_seq, che parte da T50001
# (migrazione v0.2.3); quelle storiche arrivano a T15305.
PRIMA_ASSEGNAZIONE_APP = "T50001"

SQL_SCHEMA = """
CREATE SCHEMA IF NOT EXISTS demo;
CREATE TABLE IF NOT EXISTS demo.marcatore (
    unico          boolean PRIMARY KEY DEFAULT true CHECK (unico),
    settimana      date NOT NULL,
    preparato_il   timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS demo.esito_reale (
    assegnazione_id text PRIMARY KEY,
    stato           text NOT NULL,
    ore_effettive   numeric,
    sostituto_id    text
);
CREATE TABLE IF NOT EXISTS demo.donazione_iniziale (
    donazione_id    text PRIMARY KEY,
    stato_corrente  text NOT NULL
);
"""


def leggi_marcatore(conn):
    esiste = conn.execute(text("SELECT to_regclass('demo.marcatore') IS NOT NULL")).scalar()
    if not esiste:
        return None
    return conn.execute(text("SELECT settimana, preparato_il FROM demo.marcatore")).mappings().first()


def _togli_azioni_demo(conn, settimana: date, dal) -> dict:
    """Cancella quello che è stato fatto in diretta dopo `dal` e rimette le assegnazioni a 'pianificato'."""
    n = {}
    n["assegnazioni_app_tolte"] = conn.execute(text("""
        DELETE FROM solidale.assegnazione a USING solidale.turno t
        WHERE t.id = a.turno_id AND t.data >= :sett AND a.id >= :prima_app
    """), {"sett": settimana, "prima_app": PRIMA_ASSEGNAZIONE_APP}).rowcount
    n["assegnazioni_ripianificate"] = conn.execute(text("""
        UPDATE solidale.assegnazione a
        SET stato = 'pianificato', ore_effettive = NULL, sostituto_id = NULL
        FROM demo.esito_reale e
        WHERE e.assegnazione_id = a.id
          AND (a.stato <> 'pianificato' OR a.ore_effettive IS NOT NULL OR a.sostituto_id IS NOT NULL)
    """)).rowcount
    n["segnalazioni_tolte"] = conn.execute(text(
        "DELETE FROM solidale.segnalazione WHERE creata_il >= :dal"), {"dal": dal}).rowcount
    n["donazioni_tolte"] = conn.execute(text("""
        DELETE FROM solidale.donazione d
        WHERE NOT EXISTS (SELECT 1 FROM demo.donazione_iniziale i WHERE i.donazione_id = d.id)
    """)).rowcount
    n["cambi_stato_donazione_tolti"] = conn.execute(text(
        "DELETE FROM solidale.stato_donazione WHERE cambiato_il >= :dal"), {"dal": dal}).rowcount
    n["stati_donazione_rimessi"] = conn.execute(text("""
        UPDATE solidale.donazione d SET stato_corrente = CAST(i.stato_corrente AS solidale.stato_donazione_t)
        FROM demo.donazione_iniziale i
        WHERE i.donazione_id = d.id AND d.stato_corrente::text <> i.stato_corrente
    """)).rowcount
    n["trasferimenti_tolti"] = conn.execute(text(
        "DELETE FROM solidale.trasferimento_suggerito WHERE settimana = :sett"), {"sett": settimana}).rowcount
    return n


def prepara(engine: Engine, settimana: date) -> dict:
    if settimana.weekday() != 0:
        raise ValueError(f"{settimana} non è un lunedì")
    with engine.begin() as conn:
        conn.execute(text(SQL_SCHEMA))
        m = leggi_marcatore(conn)
        if m is not None and m["settimana"] != settimana:
            raise RuntimeError(f"Il database è già preparato per la settimana {m['settimana']}: "
                               "prima lancia `ripristina`.")
        salvate = conn.execute(text("""
            INSERT INTO demo.esito_reale (assegnazione_id, stato, ore_effettive, sostituto_id)
            SELECT a.id, a.stato::text, a.ore_effettive, a.sostituto_id
            FROM solidale.assegnazione a JOIN solidale.turno t ON t.id = a.turno_id
            WHERE t.data >= :sett AND a.id < :prima_app
            ON CONFLICT (assegnazione_id) DO NOTHING
        """), {"sett": settimana, "prima_app": PRIMA_ASSEGNAZIONE_APP}).rowcount
        conn.execute(text("""
            INSERT INTO demo.donazione_iniziale (donazione_id, stato_corrente)
            SELECT id, stato_corrente::text FROM solidale.donazione
            ON CONFLICT (donazione_id) DO NOTHING
        """))
        ripianificate = conn.execute(text("""
            UPDATE solidale.assegnazione a
            SET stato = 'pianificato', ore_effettive = NULL, sostituto_id = NULL
            FROM demo.esito_reale e WHERE e.assegnazione_id = a.id AND a.stato <> 'pianificato'
        """)).rowcount
        conn.execute(text("""
            INSERT INTO demo.marcatore (unico, settimana, preparato_il) VALUES (true, :sett, now())
            ON CONFLICT (unico) DO NOTHING
        """), {"sett": settimana})
    esito = {"esiti_reali_salvati": salvate, "assegnazioni_ripianificate": ripianificate}
    esito["passo_settimanale"] = esegui_settimana(engine, settimana)
    # Distribuzioni stimate dal bilancio di magazzino (W4-15): servono ai kg distribuiti e ai pasti di Impatto
    esito["distribuzioni_stimate"] = aggiorna_distribuzioni(engine)
    return esito


def azzera(engine: Engine) -> dict:
    with engine.begin() as conn:
        m = leggi_marcatore(conn)
        if m is None:
            raise RuntimeError("Il database non è preparato per la demo: lancia prima `prepara`.")
        esito = _togli_azioni_demo(conn, m["settimana"], m["preparato_il"])
        conn.execute(text("UPDATE demo.marcatore SET preparato_il = now()"))
    esito["passo_settimanale"] = esegui_settimana(engine, m["settimana"])
    return esito


def ripristina(engine: Engine) -> dict:
    with engine.begin() as conn:
        m = leggi_marcatore(conn)
        if m is None:
            raise RuntimeError("Il database non è preparato per la demo: non c'è niente da ripristinare.")
        esito = _togli_azioni_demo(conn, m["settimana"], m["preparato_il"])
        esito["esiti_reali_rimessi"] = conn.execute(text("""
            UPDATE solidale.assegnazione a
            SET stato = CAST(e.stato AS solidale.stato_assegnazione),
                ore_effettive = e.ore_effettive, sostituto_id = e.sostituto_id
            FROM demo.esito_reale e WHERE e.assegnazione_id = a.id
        """)).rowcount
        conn.execute(text("DROP SCHEMA demo CASCADE"))
    esito["passo_settimanale"] = esegui_settimana(engine, m["settimana"])
    return esito


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Database pronto per la demo, azzerato dopo una prova, ripristinato.")
    sotto = parser.add_subparsers(dest="comando", required=True)
    p = sotto.add_parser("prepara", help="Prepara la settimana della demo")
    p.add_argument("--settimana", required=True, help="Lunedì della demo (AAAA-MM-GG)")
    sotto.add_parser("azzera", help="Toglie le azioni fatte durante una prova")
    sotto.add_parser("ripristina", help="Rimette il database com'era prima di prepara")
    sotto.add_parser("stato", help="Dice se il database è preparato")
    args = parser.parse_args()

    from CollegamentoDB.collegamentoDB import db
    if args.comando == "stato":
        with db.engine.connect() as conn:
            m = leggi_marcatore(conn)
        print("Database non preparato per la demo." if m is None else
              f"Preparato per la settimana {m['settimana']} (ultimo azzeramento {m['preparato_il']:%d/%m %H:%M}).")
        return
    if args.comando == "prepara":
        esito = prepara(db.engine, date.fromisoformat(args.settimana))
    elif args.comando == "azzera":
        esito = azzera(db.engine)
    else:
        esito = ripristina(db.engine)
    for chiave, valore in esito.items():
        print(f"{chiave}: {valore}")


if __name__ == "__main__":
    main()
