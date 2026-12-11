import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import jwt
import bcrypt
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from login.autenticazione import get_current_user
from login.login import esegui_login


class SessioneFinta:
    def __init__(self, utente):
        self.utente = utente
        self.chiusa = False

    def query(self, _modello):
        return self

    def filter(self, _condizione):
        return self

    def first(self):
        return self.utente

    def close(self):
        self.chiusa = True


class TestGetCurrentUser(unittest.TestCase):
    def setUp(self):
        self.utente = SimpleNamespace(
            id=7,
            email="utente@example.test",
            ruolo="operatore",
            soggetto_id="OP01",
            attivo=True,
            password_hash=bcrypt.hashpw(
                b"password-corretta",
                bcrypt.gensalt(),
            ).decode("utf-8"),
        )
        self.sessione = SessioneFinta(self.utente)
        self.secret = "test-jwt-secret-long-enough-for-hs256-tests"
        self.secret_patch = patch.dict("os.environ", {"JWT_SECRET": self.secret})
        self.secret_patch.start()
        self.addCleanup(self.secret_patch.stop)

    def test_returns_public_user_for_valid_token(self):
        token = jwt.encode(
            {
                "sub": str(self.utente.id),
                "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
            },
            self.secret,
            algorithm="HS256",
        )
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials=token,
        )

        self.assertEqual(
            get_current_user(credentials, self.sessione),
            {
                "id": 7,
                "email": "utente@example.test",
                "ruolo": "operatore",
                "soggetto_id": "OP01",
            },
        )

    def test_login_uses_mocked_database_session(self):
        from login import login as login_module

        with patch.object(
            login_module.db,
            "get_session",
            return_value=self.sessione,
        ) as get_session:
            result = esegui_login("utente@example.test", "password-corretta")

        get_session.assert_called_once_with()
        self.assertTrue(self.sessione.chiusa)
        self.assertTrue(result["successo"])
        self.assertEqual(result["id"], 7)

    def test_rejects_missing_expired_and_invalid_tokens(self):
        expired_token = jwt.encode(
            {
                "sub": str(self.utente.id),
                "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
            },
            self.secret,
            algorithm="HS256",
        )
        expired_credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials=expired_token,
        )
        invalid_credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials="not-a-jwt",
        )

        for credentials in (None, expired_credentials, invalid_credentials):
            with self.subTest(credentials=credentials), self.assertRaises(
                HTTPException
            ) as context:
                get_current_user(credentials, self.sessione)
            self.assertEqual(context.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
