-- Migrazione contratto v0.2.4 (da lanciare dopo migrazione_contratto_v0_2_3.sql). Si può rilanciare.
--
-- Correzione: la sequenza dei codici delle donazioni create dall'app partiva da DON-10001 (schema v1.0/v1.1),
-- ma lo storico caricato arriva a DON-10110. La prima donazione inserita dall'app (POST /api/donazioni,
-- offerta di un donatore o merce registrata dall'operatore) andava quindi in errore per codice duplicato.
-- Come per le assegnazioni (T50001), le donazioni dell'app partono da DON-50001.
-- Il controllo sul formato (DON- più 5 cifre) resta valido fino a DON-99999.

SELECT setval('solidale.donazione_app_seq',
              greatest(50000, (SELECT last_value FROM solidale.donazione_app_seq)), true);

-- Per sicurezza, lo stesso per le assegnazioni create dall'app (già a T50001 dalla v0.2.3).
SELECT setval('solidale.assegnazione_app_seq',
              greatest(50000, (SELECT last_value FROM solidale.assegnazione_app_seq)), true);
