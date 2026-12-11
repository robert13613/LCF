# Modulo `WRDati`

`WRDati` contiene gli helper di accesso SQL alle segnalazioni, richiamati dalle
rotte del router principale `backend/server/server_web.py`. Non registra router
FastAPI né endpoint HTTP.

## Funzioni

- `leggi_segnalazioni(sessione, stato=None, limite=50)` legge le segnalazioni
  recenti, eventualmente filtrate per stato.
- `inserisci_segnalazione(sessione, dati)` salva una segnalazione e restituisce
  il suo ID.
- `aggiorna_stato_segnalazione(sessione, segnalazione_id, dati)` cambia lo stato
  e restituisce i campi aggiornati; solleva `LookupError` se l'ID non esiste.

Le query usano parametri SQL bindati. Gli helper di scrittura confermano la
transazione quando riescono e la annullano in caso di errore. L'endpoint di
creazione anonimizza il testo prima di chiamare l'helper.

## API

Le operazioni HTTP sono esposte dal router principale:

- `GET /api/segnalazioni?stato=aperta&limite=50`
- `POST /api/segnalazioni`
- `PATCH /api/segnalazioni/{segnalazione_id}`

Richiedono un token Bearer ottenuto tramite `POST /api/auth/login`. Il contratto
completo è in `docs/api/openapi.yaml`.

## Test

Da `backend`, eseguire i test di validazione del payload con:

```powershell
python -m unittest WRDati.test_wr_dati
```
