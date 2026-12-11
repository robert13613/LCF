import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from CollegamentoDB.collegamentoDB import db
from models.utente import Utente


bearer_scheme = HTTPBearer(auto_error=False)


def get_db():
    sessione = db.get_session()
    try:
        yield sessione
    finally:
        sessione.close()


def dati_pubblici_utente(utente: Utente) -> dict:
    return {
        "id": utente.id,
        "email": utente.email,
        "ruolo": utente.ruolo,
        "soggetto_id": utente.soggetto_id,
    }


def crea_access_token(utente: Utente) -> str:
    scadenza = datetime.now(timezone.utc) + timedelta(
        minutes=int(os.getenv("JWT_EXPIRE_MINUTES", "480"))
    )
    return jwt.encode(
        {"sub": str(utente.id), "exp": scadenza},
        os.getenv("JWT_SECRET", "dev-secret-cambiami-in-produzione"),
        algorithm="HS256",
    )


def _errore_autenticazione() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token mancante, scaduto o non valido.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    sessione: Session = Depends(get_db),
) -> dict:
    if credentials is None:
        raise _errore_autenticazione()

    try:
        payload = jwt.decode(
            credentials.credentials,
            os.getenv("JWT_SECRET", "dev-secret-cambiami-in-produzione"),
            algorithms=["HS256"],
        )
        utente_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise _errore_autenticazione() from None

    utente = sessione.query(Utente).filter(Utente.id == utente_id).first()
    if utente is None or not utente.attivo:
        raise _errore_autenticazione()
    return dati_pubblici_utente(utente)
