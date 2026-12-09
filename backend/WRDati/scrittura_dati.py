import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

sys.path.append(str(Path(__file__).resolve().parents[1]))

from CollegamentoDB.collegamentoDB import db
from WRDati.lettura_dati import (
    ErroreLetturaDati,
    leggi_anagrafiche,
    leggi_feedback,
    leggi_scadenze,
    leggi_segnalazioni,
    leggi_turni,
)
from server.server_web import ApiError, anonimizza_testo


class NuovoFeedback(BaseModel):
    ruolo_autore: Literal["volontario", "beneficiario", "donatore", "visitatore"]
    punto_id: Optional[str] = Field(None, pattern=r"^PR\d{2}$")
    voto: int = Field(..., ge=1, le=5)
    commento: Optional[str] = Field(None, max_length=2000)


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


def get_db():
    sessione = db.get_session()
    try:
        yield sessione
    finally:
        sessione.close()


def inserisci_feedback(sessione: Session, dati: NuovoFeedback) -> dict:
    ora_ricezione = datetime.now(timezone.utc)
    testo = anonimizza_testo(dati.commento or "") or ""
    try:
        feedback_id = sessione.execute(
            text(
                """
                INSERT INTO solidale.messaggio (
                    fonte, ricevuto_il, autore_ruolo, punto_id, voto,
                    testo_anonimizzato
                )
                VALUES (
                    'feedback_app', :ricevuto_il, :ruolo, :punto, :voto, :testo
                )
                RETURNING id;
                """
            ),
            {
                "ricevuto_il": ora_ricezione,
                "ruolo": dati.ruolo_autore,
                "punto": dati.punto_id,
                "voto": dati.voto,
                "testo": testo,
            },
        ).scalar_one()
        sessione.commit()
        return {"id": feedback_id, "ricevuto_il": ora_ricezione}
    except Exception as exc:
        sessione.rollback()
        raise ErroreScritturaDati(
            "Errore durante il salvataggio del feedback; la transazione è stata annullata."
        ) from exc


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
                "testo": anonimizza_testo(dati.testo_anonimizzato),
                "donazione_id": dati.donazione_id,
                "punto_id": dati.punto_id,
                "turno_id": dati.turno_id,
            },
        ).scalar_one()
        sessione.commit()
        return segnalazione_id
    except Exception as exc:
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
    except Exception as exc:
        sessione.rollback()
        raise ErroreScritturaDati(
            "Errore durante l'aggiornamento della segnalazione; la transazione è stata annullata."
        ) from exc


router = APIRouter(prefix="/api/dati", tags=["Dati applicativi"])


@router.get("/anagrafiche")
def api_leggi_anagrafiche(sessione: Session = Depends(get_db)):
    try:
        return leggi_anagrafiche(sessione)
    except ErroreLetturaDati as exc:
        raise ApiError(500, "errore_database", str(exc)) from exc


@router.get("/turni")
def api_leggi_turni(
    punto: Optional[str] = Query(None, pattern=r"^PR\d{2}$"),
    settimana: Optional[date] = Query(None),
    sessione: Session = Depends(get_db),
):
    try:
        return leggi_turni(sessione, punto, settimana)
    except ValueError as exc:
        raise ApiError(400, "parametro_non_valido", str(exc)) from exc
    except ErroreLetturaDati as exc:
        raise ApiError(500, "errore_database", str(exc)) from exc


@router.get("/scadenze")
def api_leggi_scadenze(
    punto: str = Query(..., pattern=r"^PR\d{2}$"),
    settimana: Optional[date] = Query(None),
    sessione: Session = Depends(get_db),
):
    try:
        return leggi_scadenze(sessione, punto, settimana)
    except ValueError as exc:
        raise ApiError(400, "parametro_non_valido", str(exc)) from exc
    except ErroreLetturaDati as exc:
        raise ApiError(500, "errore_database", str(exc)) from exc


@router.get("/feedback")
def api_leggi_feedback(
    feedback_id: Optional[int] = Query(None, gt=0),
    limite: int = Query(50, ge=1, le=100),
    sessione: Session = Depends(get_db),
):
    try:
        return leggi_feedback(sessione, feedback_id, limite)
    except ErroreLetturaDati as exc:
        raise ApiError(500, "errore_database", str(exc)) from exc


@router.post("/feedback", status_code=201)
def api_inserisci_feedback(
    dati: NuovoFeedback,
    sessione: Session = Depends(get_db),
):
    try:
        return inserisci_feedback(sessione, dati)
    except ErroreScritturaDati as exc:
        raise ApiError(500, "errore_database", str(exc)) from exc


@router.get("/segnalazioni")
def api_leggi_segnalazioni(
    stato: Optional[Literal["aperta", "in_gestione", "chiusa"]] = None,
    limite: int = Query(50, ge=1, le=100),
    sessione: Session = Depends(get_db),
):
    try:
        return leggi_segnalazioni(sessione, stato, limite)
    except ErroreLetturaDati as exc:
        raise ApiError(500, "errore_database", str(exc)) from exc


@router.post("/segnalazioni", status_code=201)
def api_inserisci_segnalazione(
    dati: NuovaSegnalazione,
    sessione: Session = Depends(get_db),
):
    try:
        return {"id": inserisci_segnalazione(sessione, dati)}
    except ErroreScritturaDati as exc:
        raise ApiError(500, "errore_database", str(exc)) from exc


@router.patch("/segnalazioni/{segnalazione_id}")
def api_aggiorna_segnalazione(
    segnalazione_id: int,
    dati: AggiornamentoStatoSegnalazione,
    sessione: Session = Depends(get_db),
):
    try:
        return aggiorna_stato_segnalazione(sessione, segnalazione_id, dati)
    except LookupError as exc:
        raise ApiError(404, "non_trovato", str(exc)) from exc
    except ErroreScritturaDati as exc:
        raise ApiError(500, "errore_database", str(exc)) from exc
