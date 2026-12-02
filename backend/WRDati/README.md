# Modulo `WRDati`

`WRDati` raccoglie le operazioni di lettura e scrittura dei dati usati dalle
schermate e dai form dell'applicazione. Le API sono esposte con FastAPI e
accedono a PostgreSQL/Supabase usando l'istanza e le sessioni condivise di
`CollegamentoDB`.

## Struttura

- `lettura_dati.py`: funzioni per leggere anagrafiche, turni, scadenze,
  feedback e segnalazioni.
- `scrittura_dati.py`: schemi Pydantic, funzioni di inserimento e
  aggiornamento e router FastAPI.
- `test_wr_dati.py`: test manuale end-to-end con inserimento, rilettura e
  rimozione del feedback di prova.
- `__init__.py`: rende la cartella importabile come package Python.

Le tabelle operative interrogate appartengono allo schema PostgreSQL `solidale`.
Le query usano i nomi delle colonne definiti nello schema del progetto. Al
momento `models/turni.py` e `models/volontario.py` non contengono mapping ORM
operativi; per questo modulo le letture e le scritture usano query SQL
parametrizzate tramite SQLAlchemy. Non vengono creati engine o credenziali
separati: la configurazione resta in `CollegamentoDB/collegamentoDB.py`.

## Letture disponibili

Le funzioni ricevono una sessione SQLAlchemy già aperta dal chiamante:

| Funzione | Dati restituiti |
| --- | --- |
| `leggi_anagrafiche(sessione)` | Punti di ritiro, categorie prodotto e intervallo delle settimane disponibili. |
| `leggi_turni(sessione, punto=None, settimana=None)` | Turni e assegnazioni della settimana selezionata, eventualmente filtrati per punto. |
| `leggi_scadenze(sessione, punto, settimana=None)` | Giacenze positive del punto e classe di urgenza della scadenza. |
| `leggi_feedback(sessione, feedback_id=None, limite=50)` | Feedback più recenti o un feedback identificato dal suo ID. |
| `leggi_segnalazioni(sessione, stato=None, limite=50)` | Segnalazioni recenti, eventualmente filtrate per stato. |

Per turni e scadenze, `settimana` deve essere un lunedì. Se non viene indicata,
si usa l'ultima data di rilevazione delle giacenze; se non ce ne sono, il lunedì
della settimana corrente. Le letture sollevano `ErroreLetturaDati` in caso di
errore SQLAlchemy e annullano la transazione della sessione.

## API HTTP

Il router è registrato in `backend/main.py` con prefisso `/api/dati`. Avviare il
backend dalla cartella `backend` e aprire `http://127.0.0.1:8000/docs` per
provare gli endpoint in Swagger UI.

| Metodo | Endpoint | Funzione |
| --- | --- | --- |
| `GET` | `/api/dati/anagrafiche` | Legge punti, categorie e settimane disponibili. |
| `GET` | `/api/dati/turni?punto=PR03&settimana=2026-10-26` | Legge i turni della settimana. Entrambi i parametri sono facoltativi. |
| `GET` | `/api/dati/scadenze?punto=PR03&settimana=2026-10-26` | Legge le scadenze di un punto. `punto` è obbligatorio. |
| `GET` | `/api/dati/feedback?limite=20` | Legge i feedback; `feedback_id` permette di cercarne uno specifico. |
| `POST` | `/api/dati/feedback` | Registra un feedback e restituisce HTTP `201`. |
| `GET` | `/api/dati/segnalazioni?stato=aperta` | Legge le segnalazioni, facoltativamente filtrate per stato. |
| `POST` | `/api/dati/segnalazioni` | Registra una segnalazione e restituisce HTTP `201`. |
| `PATCH` | `/api/dati/segnalazioni/{segnalazione_id}` | Aggiorna lo stato di una segnalazione. |

### Esempi di richieste

`POST /api/dati/feedback`:

```json
{
  "ruolo_autore": "visitatore",
  "punto_id": "PR03",
  "voto": 5,
  "commento": "Servizio molto utile."
}
```

Vincoli: `ruolo_autore` deve essere `volontario`, `beneficiario`, `donatore` o
`visitatore`; il voto è compreso tra 1 e 5; `punto_id` è facoltativo e, se
presente, deve rispettare il formato `PRnn`; il commento può contenere al
massimo 2000 caratteri.

`POST /api/dati/segnalazioni`:

```json
{
  "origine": "app",
  "categoria": "turno_scoperto",
  "priorita": "media",
  "testo_anonimizzato": "Serve una sostituzione per il turno.",
  "punto_id": "PR03"
}
```

La segnalazione deve riferirsi ad almeno uno tra `donazione_id`, `punto_id` e
`turno_id`. `origine` ammette `app` o `messaggio`; in quest'ultimo caso
`messaggio_id` è obbligatorio. La priorità ammette `bassa`, `media` o `alta`.
Gli eventuali riferimenti devono inoltre esistere nel database per rispettare
i vincoli di chiave esterna.

`PATCH /api/dati/segnalazioni/123`:

```json
{
  "stato": "chiusa"
}
```

Gli stati ammessi sono `aperta`, `in_gestione` e `chiusa`. Chiudendo una
segnalazione viene valorizzata `chiusa_il`; riaprendola o mettendola in
gestione, il campo viene azzerato.

## Scritture, privacy ed errori

Le funzioni `inserisci_feedback`, `inserisci_segnalazione` e
`aggiorna_stato_segnalazione` ricevono una sessione e uno schema Pydantic:

- eseguono le query con parametri bindati, evitando di interpolare i valori
  ricevuti nei comandi SQL;
- eseguono `commit()` quando l'operazione termina correttamente;
- su eccezione eseguono `rollback()` e rilanciano `ErroreScritturaDati`;
- chiudono la sessione API al termine della richiesta tramite `get_db()`.

I testi inviati per feedback e segnalazioni passano dalla funzione
`anonimizza_testo` già usata dal backend prima di essere salvati. Le eccezioni
applicative sono convertite nel formato di errore JSON già adottato dal server.
Un ID di segnalazione inesistente restituisce HTTP `404`; dati non validi
vengono rifiutati da Pydantic.

## Configurazione e avvio

Configurare le variabili `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` e
`DB_NAME` nel file `.env` previsto da `CollegamentoDB` (accanto a
`collegamentoDB.py`). Non inserire credenziali nel codice o negli esempi.

Dalla cartella `backend`:

```powershell
python main.py
```

## Test manuale con il database

Con dipendenze installate e database raggiungibile, dalla cartella `backend`:

```powershell
python -m WRDati.test_wr_dati
```

Lo script verifica la connessione, inserisce un feedback di prova, lo rilegge
per ID e infine lo elimina. Stampa `OK` o `ERRORE` per i passaggi e restituisce
un codice di uscita diverso da zero se il test fallisce. La sessione viene
chiusa anche in caso di errore; se l'inserimento è riuscito, la pulizia del
record viene tentata anche quando la verifica di lettura fallisce.

Il test scrive sul database configurato: eseguirlo solo su un ambiente nel
quale è consentito creare e cancellare un feedback temporaneo.
