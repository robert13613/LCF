from typing import Optional

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


class ErroreLetturaDati(RuntimeError):
    """Errore durante il recupero dei dati applicativi."""


def leggi_segnalazioni(
    sessione: Session,
    stato: Optional[str] = None,
    limite: int = 50,
) -> list[dict]:
    filtro_stato = ""
    parametri = {"limite": limite}
    if stato:
        filtro_stato = "AND stato = :stato"
        parametri["stato"] = stato

    try:
        righe = sessione.execute(
            text(
                f"""
                SELECT id, origine, messaggio_id, autore_ruolo, creata_il,
                       categoria, priorita, stato, chiusa_il, testo_anonimizzato,
                       donazione_id, punto_id, turno_id
                FROM solidale.segnalazione
                WHERE true {filtro_stato}
                ORDER BY creata_il DESC
                LIMIT :limite;
                """
            ),
            parametri,
        ).mappings().all()
    except SQLAlchemyError as exc:
        sessione.rollback()
        raise ErroreLetturaDati(
            "Errore durante la lettura delle segnalazioni dal database."
        ) from exc

    return [dict(riga) for riga in righe]
