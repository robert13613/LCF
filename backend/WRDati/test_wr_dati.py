import sys
from uuid import uuid4
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

sys.path.append(str(Path(__file__).resolve().parents[1]))

from CollegamentoDB.collegamentoDB import db
from WRDati.lettura_dati import ErroreLetturaDati, leggi_feedback
from WRDati.scrittura_dati import (
    ErroreScritturaDati,
    NuovoFeedback,
    inserisci_feedback,
)


def esegui_test() -> bool:
    sessione = None
    feedback_id = None
    riuscito = True

    try:
        with db.engine.connect() as connessione:
            connessione.execute(text("SELECT 1"))
        print("OK - Connessione al database verificata.")
    except SQLAlchemyError as exc:
        print(f"ERRORE - Connessione al database non riuscita: {exc}")
        return False

    sessione = db.get_session()
    try:
        try:
            dati = NuovoFeedback(
                ruolo_autore="visitatore",
                voto=5,
                commento=f"Test automatico WRDati {uuid4().hex}",
            )
            risultato = inserisci_feedback(sessione, dati)
            feedback_id = risultato["id"]
            print(f"OK - Feedback di prova salvato (id {feedback_id}).")
        except ErroreScritturaDati as exc:
            print(f"ERRORE - Inserimento del feedback: {exc}")
            riuscito = False

        if feedback_id is not None:
            try:
                risultati = leggi_feedback(sessione, feedback_id=feedback_id, limite=1)
                if not risultati or risultati[0]["id"] != feedback_id:
                    raise ErroreLetturaDati(
                        "Il feedback appena salvato non è stato trovato."
                    )
                print("OK - Il feedback salvato è stato riletto correttamente.")
            except ErroreLetturaDati as exc:
                print(f"ERRORE - Verifica del feedback: {exc}")
                riuscito = False
            finally:
                try:
                    sessione.execute(
                        text("DELETE FROM solidale.messaggio WHERE id = :id;"),
                        {"id": feedback_id},
                    )
                    sessione.commit()
                    print("OK - Dato di prova rimosso.")
                except SQLAlchemyError as exc:
                    sessione.rollback()
                    print(f"ERRORE - Rimozione del dato di prova: {exc}")
                    riuscito = False
        else:
            print(
                "ERRORE - Lettura non eseguita: nessun feedback di prova da verificare."
            )
            print("OK - Nessun dato di prova da rimuovere.")
    finally:
        try:
            if sessione.in_transaction():
                sessione.rollback()
        finally:
            sessione.close()
    return riuscito


if __name__ == "__main__":
    sys.exit(0 if esegui_test() else 1)
