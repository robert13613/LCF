"""Crea (o aggiorna) gli account della demo del 18/12 in riservato.utente (W4-21).

Uso dalla cartella backend/ (database del .env di CollegamentoDB):
    python -m login.crea_utenti_demo

Chiede la password da tastiera senza mostrarla (una sola, uguale per tutti gli account della demo,
oppure una per account) e salva solo l'hash bcrypt. La password non va scritta nel codice, in chat,
su WhatsApp o su GitHub: si dice a voce a chi fa la demo.
Si può rilanciare: se l'email esiste già aggiorna password, ruolo e codice.
"""
from __future__ import annotations

import getpass

import bcrypt
from sqlalchemy import text

# email, ruolo, soggetto_id (codice nei dati: V.. volontario, D.. donatore, vuoto per admin e operatori)
UTENTI_DEMO = [
    ("admin@demo.buby", "admin", None),
    ("operatrice@demo.buby", "operatore", None),
    ("v008@demo.buby", "volontario", "V008"),
    ("v022@demo.buby", "volontario", "V022"),
    ("d001@demo.buby", "donatore", "D001"),
]


def chiedi_password(per: str) -> str:
    while True:
        p1 = getpass.getpass(f"Password per {per}: ")
        if len(p1) < 8:
            print("Almeno 8 caratteri.")
            continue
        if p1 == getpass.getpass("Ripeti la password: "):
            return p1
        print("Le due password non coincidono.")


def main():
    from CollegamentoDB.collegamentoDB import db
    stessa = input("Stessa password per tutti gli account della demo? [s/n] ").strip().lower() != "n"
    comune = chiedi_password("tutti gli account") if stessa else None
    with db.engine.begin() as conn:
        for email, ruolo, soggetto in UTENTI_DEMO:
            password = comune or chiedi_password(email)
            hash_pw = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
            conn.execute(text("""
                INSERT INTO riservato.utente (email, password_hash, ruolo, soggetto_id, attivo)
                VALUES (:email, :hash, CAST(:ruolo AS riservato.ruolo_utente), :sogg, true)
                ON CONFLICT (email) DO UPDATE
                SET password_hash = EXCLUDED.password_hash, ruolo = EXCLUDED.ruolo,
                    soggetto_id = EXCLUDED.soggetto_id, attivo = true
            """), {"email": email, "hash": hash_pw, "ruolo": ruolo, "sogg": soggetto})
            print(f"  {email:24} {ruolo:11} {soggetto or ''}")
    print("Account della demo pronti.")


if __name__ == "__main__":
    main()
