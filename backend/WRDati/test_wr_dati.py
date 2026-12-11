import unittest
from unittest.mock import Mock, patch

from pydantic import ValidationError
from sqlalchemy.orm import Session

from WRDati.lettura_dati import leggi_segnalazioni
from WRDati.scrittura_dati import NuovaSegnalazione, inserisci_segnalazione


class TestNuovaSegnalazione(unittest.TestCase):
    def test_requires_at_least_one_entity_reference(self):
        with self.assertRaises(ValidationError):
            NuovaSegnalazione(categoria="turno_scoperto")

    def test_message_origin_requires_message_id(self):
        with self.assertRaises(ValidationError):
            NuovaSegnalazione(
                origine="messaggio",
                categoria="turno_scoperto",
                punto_id="PR03",
            )

    def test_accepts_valid_app_report(self):
        report = NuovaSegnalazione(
            categoria="turno_scoperto",
            punto_id="PR03",
        )
        self.assertEqual(report.origine, "app")
        self.assertEqual(report.priorita, "media")


class TestOperazioniDatabaseSegnalazioni(unittest.TestCase):
    def test_reads_reports_from_mocked_session(self):
        risultato = Mock()
        risultato.mappings.return_value.all.return_value = [{"id": 21}]
        sessione = Mock(spec=Session)

        with patch.object(
            sessione,
            "execute",
            return_value=risultato,
        ) as execute:
            righe = leggi_segnalazioni(sessione, stato="aperta", limite=10)

        self.assertEqual(righe, [{"id": 21}])
        self.assertEqual(execute.call_args.args[1], {"limite": 10, "stato": "aperta"})
        sessione.rollback.assert_not_called()

    def test_inserts_report_with_mocked_session(self):
        risultato = Mock()
        risultato.scalar_one.return_value = 22
        sessione = Mock(spec=Session)
        dati = NuovaSegnalazione(
            categoria="turno_scoperto",
            punto_id="PR03",
        )

        with patch.object(
            sessione,
            "execute",
            return_value=risultato,
        ) as execute:
            segnalazione_id = inserisci_segnalazione(sessione, dati)

        self.assertEqual(segnalazione_id, 22)
        self.assertEqual(execute.call_args.args[1]["punto_id"], "PR03")
        sessione.commit.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
