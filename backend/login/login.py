import sys
from pathlib import Path

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.utente import Utente
from CollegamentoDB.collegamentoDB import db
from .autenticazione import (
    crea_access_token,
    dati_pubblici_utente,
    get_current_user,
    get_db,
)


class CredenzialiLogin(BaseModel):
    email: str = Field(..., min_length=1, max_length=320)
    password: str = Field(..., min_length=1)


router = APIRouter(prefix="/api/auth", tags=["Autenticazione"])


def _password_valida(utente: Utente, password: str) -> bool:
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"),
            utente.password_hash.encode("utf-8"),
        )
    except (TypeError, ValueError):
        return False


def esegui_login(email: str, password: str) -> dict:
    sessione = db.get_session()
    try:
        utente = sessione.query(Utente).filter(Utente.email == email).first()
        if not utente or not _password_valida(utente, password):
            return {"successo": False, "messaggio": "Email o password errate."}
        if not utente.attivo:
            return {"successo": False, "messaggio": "Account disattivato."}
        return {
            "successo": True,
            "messaggio": "Login effettuato con successo!",
            "id": utente.id,
            "ruolo": utente.ruolo,
            "soggetto_id": utente.soggetto_id,
        }
    finally:
        sessione.close()


@router.post("/login")
def login(
    credenziali: CredenzialiLogin,
    sessione: Session = Depends(get_db),
):
    utente = (
        sessione.query(Utente)
        .filter(Utente.email == credenziali.email)
        .first()
    )
    if not utente or not _password_valida(utente, credenziali.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email o password errate.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not utente.attivo:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account disattivato.",
        )

    return {
        "access_token": crea_access_token(utente),
        "token_type": "bearer",
        "utente": dati_pubblici_utente(utente),
    }


@router.get("/me")
def me(utente: dict = Depends(get_current_user)):
    return utente
