from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


class NuovaSegnalazione(BaseModel):
    origine: Literal["app", "messaggio"] = "app"
    messaggio_id: Optional[int] = Field(None, gt=0)
    autore_ruolo: Optional[
        Literal[
            "donatore",
            "partner",
            "ente_pubblico",
            "volontario",
            "operatore",
            "visitatore",
            "altro",
            "beneficiario",
        ]
    ] = None
    categoria: str = Field(..., min_length=1, max_length=100)
    priorita: Literal["bassa", "media", "alta"] = "media"
    testo_anonimizzato: Optional[str] = Field(None, max_length=2000)
    donazione_id: Optional[str] = Field(None, pattern=r"^DON-[0-9]{5}$")
    punto_id: Optional[str] = Field(None, pattern=r"^PR[0-9]{2}$")
    turno_id: Optional[int] = Field(None, gt=0)

    @model_validator(mode="after")
    def verifica_riferimenti(self):
        if not any((self.donazione_id, self.punto_id, self.turno_id)):
            raise ValueError(
                "Indicare almeno un riferimento tra donazione_id, punto_id e turno_id."
            )
        if self.origine == "messaggio" and self.messaggio_id is None:
            raise ValueError("Per origine 'messaggio' è obbligatorio messaggio_id.")
        return self


class AggiornamentoStatoSegnalazione(BaseModel):
    stato: Literal["aperta", "in_gestione", "chiusa"]


class ErroreScritturaDati(RuntimeError):
    """Errore durante il salvataggio dei dati applicativi."""


def inserisci_segnalazione(sessione: Session, dati: NuovaSegnalazione) -> int:
    try:
        segnalazione_id = sessione.execute(
            text(
                """
                INSERT INTO solidale.segnalazione (
                    origine, messaggio_id, autore_ruolo, categoria, priorita,
                    testo_anonimizzato, donazione_id, punto_id, turno_id
                )
                VALUES (
                    :origine, :messaggio_id, :autore_ruolo, :categoria, :priorita,
                    :testo, :donazione_id, :punto_id, :turno_id
                )
                RETURNING id;
                """
            ),
            {
                "origine": dati.origine,
                "messaggio_id": dati.messaggio_id,
                "autore_ruolo": dati.autore_ruolo,
                "categoria": dati.categoria,
                "priorita": dati.priorita,
                "testo": dati.testo_anonimizzato,
                "donazione_id": dati.donazione_id,
                "punto_id": dati.punto_id,
                "turno_id": dati.turno_id,
            },
        ).scalar_one()
        sessione.commit()
        return segnalazione_id
    except SQLAlchemyError as exc:
        sessione.rollback()
        raise ErroreScritturaDati(
            "Errore durante il salvataggio della segnalazione; la transazione è stata annullata."
        ) from exc


def aggiorna_stato_segnalazione(
    sessione: Session,
    segnalazione_id: int,
    dati: AggiornamentoStatoSegnalazione,
) -> dict:
    chiusa_il = datetime.now(timezone.utc) if dati.stato == "chiusa" else None
    try:
        risultato = sessione.execute(
            text(
                """
                UPDATE solidale.segnalazione
                SET stato = :stato, chiusa_il = :chiusa_il
                WHERE id = :id
                RETURNING id, stato, chiusa_il;
                """
            ),
            {
                "id": segnalazione_id,
                "stato": dati.stato,
                "chiusa_il": chiusa_il,
            },
        ).mappings().first()
        if risultato is None:
            sessione.rollback()
            raise LookupError(f"La segnalazione {segnalazione_id} non esiste.")
        sessione.commit()
        return dict(risultato)
    except LookupError:
        raise
    except SQLAlchemyError as exc:
        sessione.rollback()
        raise ErroreScritturaDati(
            "Errore durante l'aggiornamento della segnalazione; la transazione è stata annullata."
        ) from exc
