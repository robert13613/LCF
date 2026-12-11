# Buby Solidale — riassunto tecnico

> Stato ricavato dai file presenti nel workspace. Le credenziali non sono riportate; sono indicati soltanto i nomi delle variabili d'ambiente. Lo schema SQL versionato e le query del backend sono elencati separatamente quando non risultano allineati.

## 1. Albero delle cartelle e dei file principali

Sono esclusi ambienti virtuali, `.git`, cache, dipendenze installate e file temporanei.

```text
.
├── .github/
│   └── workflows/
│       └── supabase-keep-alive.yml
├── .gitignore
├── README.md
├── analisi/
│   ├── .gitkeep
│   ├── analisi_sal_numeri_grafici_aggiornato.ipynb
│   └── dati_x_SAL.ipynb
├── backend/
│   ├── CollegamentoDB/
│   │   ├── __init__.py
│   │   ├── collegamentoDB.py
│   │   ├── Prova.py
│   │   ├── readme
│   │   └── test_chiamata.py
│   ├── login/
│   │   ├── __init__.py
│   │   ├── login.py
│   │   ├── prova.py
│   │   └── readme
│   ├── models/
│   │   ├── __init__.py
│   │   ├── turni.py
│   │   ├── utente.py
│   │   └── volontario.py
│   ├── server/
│   │   ├── __init__.py
│   │   ├── readme
│   │   └── server_web.py
│   ├── WRDati/
│   │   ├── __init__.py
│   │   ├── lettura_dati.py
│   │   ├── README.md
│   │   ├── scrittura_dati.py
│   │   └── test_wr_dati.py
│   ├── documentazione_database.md
│   ├── main.py
│   ├── readme
│   └── requirements.txt
├── docs/
│   ├── api/
│   │   ├── README CONTRATTO API.md
│   │   ├── contratto_api.html
│   │   ├── openapi.yaml
│   │   └── query_contratto.sql
│   ├── schema/
│   │   ├── buby_solidale_schema_v1.0.sql
│   │   ├── buby_solidale_schema_v1.1.dbml
│   │   ├── buby_solidale_schema_v1.1.sql
│   │   ├── db_diagram_v1.1.png
│   │   └── integrated_scheme_v4-5.jpg
│   └── scelta_dello_stack_web.md
├── estrazione_messaggi.ipynb
├── frontend/
│   └── .gitkeep
├── pipeline/
│   ├── anonimizzazione_info_messaggi.ipynb
│   ├── estrazione_messaggi.py
│   ├── flow.py
│   ├── mappa_categorie.csv
│   ├── pulizia_donazioni.py
│   ├── pulizia_magazzino_turni_beneficiari.py
│   └── regole.py
└── prova/
    ├── FrontendProva/
    │   └── index.html
    └── backendProva/
        └── api_test.py
```

### Ruolo dei file

| File | Funzione |
|---|---|
| `.github/workflows/supabase-keep-alive.yml` | Workflow schedulato/manuale che invia una richiesta HTTP al REST endpoint Supabase per tenerlo attivo. |
| `.gitignore` | Esclude ambienti virtuali, `.env`, segreti, cache Python/Node e file dati indicati dalle regole Git. |
| `README.md` | Presenta obiettivi e struttura del progetto; descrive il frontend come previsto, non come codice già presente. |
| `analisi/analisi_sal_numeri_grafici_aggiornato.ipynb` | Notebook pandas/Matplotlib per pulizia e grafici di indicatori SAL (scarti, turni, beneficiari). |
| `analisi/dati_x_SAL.ipynb` | Notebook di analisi SAL con trasformazioni di date, punti, causali, categorie e quantità, e visualizzazioni. |
| `backend/CollegamentoDB/collegamentoDB.py` | Crea il `DatabaseManager`, carica la configurazione, costruisce l'engine SQLAlchemy PostgreSQL e fornisce sessioni. |
| `backend/CollegamentoDB/Prova.py` | File vuoto. |
| `backend/CollegamentoDB/test_chiamata.py` | Esempio esplorativo di query ORM per volontari; usa nomi/modello di tabella non coerenti con lo schema SQL versionato. |
| `backend/CollegamentoDB/readme` | Istruzioni di setup dell'ambiente virtuale e delle dipendenze. |
| `backend/login/login.py` | Funzione `esegui_login(email, password)`: cerca l'utente ORM e verifica l'hash con bcrypt. |
| `backend/login/prova.py` | Prova manuale interattiva del login da terminale. |
| `backend/login/readme` | Documentazione del login e di `riservato.utente`; alcuni percorsi/documenti citati non corrispondono ai file attuali. |
| `backend/models/utente.py` | Modello SQLAlchemy per `riservato.utente`. |
| `backend/models/turni.py`, `backend/models/volontario.py` | File vuoti: non definiscono modelli ORM. |
| `backend/server/server_web.py` | Router FastAPI `/api`, query SQL, validazione Pydantic e logica per API operative. |
| `backend/server/readme` | Documentazione del router principale e delle sue regole operative. |
| `backend/WRDati/lettura_dati.py` | Letture SQL parametrizzate di anagrafiche, turni, scadenze, feedback e segnalazioni. |
| `backend/WRDati/scrittura_dati.py` | Schemi Pydantic, scritture/aggiornamenti e router FastAPI `/api/dati`. |
| `backend/WRDati/test_wr_dati.py` | Test manuale DB: connessione, inserimento feedback, rilettura e cancellazione del record di prova. |
| `backend/WRDati/README.md` | Documenta funzioni, API e modalità d'esecuzione del test WRDati. |
| `backend/main.py` | Entry point FastAPI: CORS, error handlers, inclusione dei router e avvio Uvicorn. |
| `backend/documentazione_database.md` | Descrive `DatabaseManager` e i nomi delle variabili DB richieste. |
| `backend/requirements.txt` | Dipendenze Python pin-nate del backend; non contiene manifest per pipeline o frontend. |
| `docs/api/openapi.yaml` | Contratto OpenAPI 3.0 v0.2 con le 12 operazioni API del contratto. |
| `docs/api/contratto_api.html` | Versione HTML consultabile del contratto OpenAPI. |
| `docs/api/query_contratto.sql` | Query SQL di riferimento che costruiscono le risposte JSON del contratto. |
| `docs/api/README CONTRATTO API.md` | Spiega contratto, mock server Prism e processo di modifica. |
| `docs/schema/buby_solidale_schema_v1.0.sql` | DDL PostgreSQL dello schema v1.0. |
| `docs/schema/buby_solidale_schema_v1.1.sql` | DDL PostgreSQL completo v1.1, con gli schemi `solidale` e `riservato`. |
| `docs/schema/buby_solidale_schema_v1.1.dbml` | Rappresentazione DBML dello schema v1.1. |
| `docs/schema/db_diagram_v1.1.png`, `docs/schema/integrated_scheme_v4-5.jpg` | Diagrammi grafici dello schema. |
| `docs/scelta_dello_stack_web.md` | Motivazioni dello stack previsto: FastAPI, React/Vite e PostgreSQL/Supabase. |
| `estrazione_messaggi.ipynb` | Notebook Colab per estrarre messaggi da DOCX e salvarli in CSV. |
| `frontend/.gitkeep` | Segnaposto: non sono presenti sorgenti frontend né `package.json`. |
| `pipeline/regole.py` | Normalizzazione date, categorie, punti, causali e stati turno; contiene mappe di conversione. |
| `pipeline/pulizia_donazioni.py` | Pulisce donazioni da Excel, mappa le categorie e produce CSV per donazioni e righe. |
| `pipeline/pulizia_magazzino_turni_beneficiari.py` | Estrae e normalizza punti, beneficiari, giacenze, scarti e turni da fogli Excel; genera CSV e controlli `assert`. |
| `pipeline/flow.py` | Flow Prefect ETL: estrazione Excel, pulizia, validazione e caricamento PostgreSQL con pandas/SQLAlchemy. |
| `pipeline/estrazione_messaggi.py` | Estrae email/chat/note/recensioni da DOCX, anonimizza e può inserire i record in `solidale.messaggio`. |
| `pipeline/anonimizzazione_info_messaggi.ipynb` | Prototipo spaCy per anonimizzare dati personali nel testo e costruire un payload per Gemini. |
| `pipeline/mappa_categorie.csv` | Mappa nomi grezzi dei prodotti alle categorie canoniche e ai relativi pesi unitari. |
| `prova/backendProva/api_test.py` | App FastAPI isolata di prova con `POST /api/somma`; non è importata da `backend/main.py`. |
| `prova/FrontendProva/index.html` | Pagina HTML/JavaScript minimale che invia due numeri all'API di prova `/api/somma`. |
| `analisi/.gitkeep` | Segnaposto della directory di analisi. |

## 2. Stack tecnologico e dipendenze

### Implementato nel repository

- **Python** per backend e pipeline. Il readme backend dichiara Python 3.12+.
- **FastAPI** per l'app HTTP; **Uvicorn** per l'avvio; **Pydantic** per validare i body e i parametri.
- **SQLAlchemy 2.x** e **psycopg2-binary** per PostgreSQL.
- **python-dotenv** per leggere configurazioni locali.
- **PostgreSQL**, con schema v1.1 progettato per PostgreSQL 15+ e documentazione che menziona Supabase.
- **Pandas**, **Prefect** e **python-docx** usati nei sorgenti della pipeline; **Matplotlib** nei notebook di analisi; **spaCy** nel notebook di anonimizzazione.
- `requirements.txt` è in `backend/` e pinna FastAPI, Uvicorn, Pydantic, SQLAlchemy, psycopg2-binary, dotenv e dipendenze indirette. Non è presente un `package.json`.

### Stack solo previsto/non presente

`docs/scelta_dello_stack_web.md` propone React con Vite e hosting Render/Railway; il README menziona anche Vue come alternativa. Nel workspace `frontend/` contiene solo `.gitkeep`: non risultano app, manifest Node, build o test frontend. L'hosting Azure compare nel readme backend come opzione prevista, non come configurazione di deploy presente.

### Configurazione

- `CollegamentoDB` richiede i nomi `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME` dal `.env` accanto a `collegamentoDB.py`.
- Il backend legge anche `HOST` e `PORT` per l'avvio Uvicorn.
- La pipeline cerca `DATABASE_URL` o `SUPABASE_DB_URL`; in alternativa usa `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`.
- I valori di queste variabili non sono inclusi in questo documento.

## 3. Elenco completo degli endpoint API esistenti

Gli endpoint seguenti sono quelli dichiarati dai router caricati in `backend/main.py`. “Implementato” indica presenza della route e della logica nel codice, non certifica che il database remoto abbia lo schema atteso. Le discrepanze con lo schema v1.1 sono riportate nella sezione 4.

### Router `server.server_web.api` — prefisso `/api`

| Metodo HTTP | URL completo | File di definizione | Parametri/body attesi | Stato |
|---|---|---|---|---|
| GET | `/api/anagrafiche` | `backend/server/server_web.py` | Nessuno. | Implementato; query DB. |
| GET | `/api/scadenze` | `backend/server/server_web.py` | Query: `punto` obbligatorio (`PRnn`), `settimana` facoltativa (data; deve essere lunedì). | Implementato; query previsioni/giacenze da verificare rispetto a schema v1.1. |
| GET | `/api/trasferimenti` | `backend/server/server_web.py` | Query facoltative: `punto` (`PRnn`), `settimana` (lunedì). | Implementato; query DB. |
| GET | `/api/turni` | `backend/server/server_web.py` | Query facoltative: `punto` (`PRnn`), `settimana` (lunedì). | Implementato; la query del rischio usa una colonna non presente in `assegnazione` nello schema v1.1. |
| GET | `/api/assegnazioni/{assegnazione_id}/sostituti` | `backend/server/server_web.py` | Path: `assegnazione_id`. | Implementato; query DB e risposta 404 se l'assegnazione non esiste. |
| POST | `/api/assegnazioni/{assegnazione_id}/sostituzione` | `backend/server/server_web.py` | Path: `assegnazione_id`; JSON `{"sostituto_id": "Vnnn"}`. | Implementato; valida esistenza, stato e disponibilità del sostituto, poi aggiorna DB. |
| GET | `/api/impatto` | `backend/server/server_web.py` | Query: `da` facoltativo/default `2025-09`, `a` facoltativo, entrambi `YYYY-MM`; `punto` facoltativo (`PRnn`). | Implementato; la query ai campi beneficiario diverge dallo schema v1.1. |
| GET | `/api/messaggi` | `backend/server/server_web.py` | Query facoltative `categoria`, `fonte`, `punto`, `da`, `a`; `pagina` default 1; `per_pagina` default 20, max 100. | Implementato; filtra i messaggi e calcola conteggi/soddisfazione dal DB. |
| POST | `/api/feedback` | `backend/server/server_web.py` | JSON: `ruolo_autore`, `voto` (1–5); facoltativi `punto_id` (`PRnn`) e `commento` (max 2000). | Implementato; anonimizza il testo e inserisce in `solidale.messaggio` (201). |
| POST | `/api/donazioni` | `backend/server/server_web.py` | JSON: `donatore_id` (`Dnnn`), `punto_id` (`PRnn`), `data`, `righe` (almeno una: `categoria_id`, `prodotto`, `quantita`, `unita` `kg`/`pz`), `nota` facoltativa. | Implementato nel codice; nomi di colonne/tabelle non allineati allo schema v1.1. |
| POST | `/api/caricamenti` | `backend/server/server_web.py` | `multipart/form-data`: `tipo` (`giacenze`/`scarti`) e `file` `.xlsx` fino a 5 MB. | Implementato come staging e registrazione DB (202); non elabora il file e usa un nome colonna diverso dallo schema v1.1. |
| GET | `/api/caricamenti` | `backend/server/server_web.py` | Query `limite`, default 10, intervallo 1–50. | Implementato nel codice; schema DB da allineare/verificare. |

### Router `WRDati.router` — prefisso `/api/dati`

| Metodo HTTP | URL completo | File di definizione | Parametri/body attesi | Stato |
|---|---|---|---|---|
| GET | `/api/dati/anagrafiche` | `backend/WRDati/scrittura_dati.py` | Nessuno. | Implementato; delega a `lettura_dati.py`. |
| GET | `/api/dati/turni` | `backend/WRDati/scrittura_dati.py` | Query facoltative: `punto` (`PRnn`), `settimana` (lunedì). | Implementato; query DB. |
| GET | `/api/dati/scadenze` | `backend/WRDati/scrittura_dati.py` | `punto` obbligatorio (`PRnn`); `settimana` facoltativa (lunedì). | Implementato; query DB. |
| GET | `/api/dati/feedback` | `backend/WRDati/scrittura_dati.py` | Query facoltative: `feedback_id` positivo; `limite` default 50, 1–100. | Implementato; legge solo `fonte = 'feedback_app'`. |
| POST | `/api/dati/feedback` | `backend/WRDati/scrittura_dati.py` | JSON: `ruolo_autore` (volontario/beneficiario/donatore/visitatore), `voto` 1–5; `punto_id` e `commento` facoltativi. | Implementato; anonimizza e inserisce in `solidale.messaggio` (201). |
| GET | `/api/dati/segnalazioni` | `backend/WRDati/scrittura_dati.py` | Query facoltative: `stato` (aperta/in_gestione/chiusa), `limite` default 50, 1–100. | Implementato; legge da `solidale.segnalazione`. |
| POST | `/api/dati/segnalazioni` | `backend/WRDati/scrittura_dati.py` | JSON: `categoria` obbligatoria; `origine` app/messaggio (default app); priorità bassa/media/alta; testo, ruolo, `messaggio_id`, `donazione_id`, `punto_id`, `turno_id` facoltativi. Richiede almeno un riferimento tra donazione/punto/turno; per origine messaggio richiede `messaggio_id`. | Implementato; inserisce in `solidale.segnalazione` (201). |
| PATCH | `/api/dati/segnalazioni/{segnalazione_id}` | `backend/WRDati/scrittura_dati.py` | Path intero; JSON `{"stato": "aperta" \| "in_gestione" \| "chiusa"}`. | Implementato; aggiorna lo stato, 404 se non trovato. |

### Login e prove isolate

| Metodo HTTP | URL completo | File di definizione | Parametri/body attesi | Stato |
|---|---|---|---|---|
| — | Nessun endpoint login registrato | `backend/login/login.py`, `backend/main.py` | È una funzione Python `esegui_login(email, password)`, non un router HTTP. L'inclusione del router login in `main.py` è commentata e il modulo non definisce un `APIRouter`. | Helper di autenticazione abbozzato, non API. |
| POST | `/api/somma` | `prova/backendProva/api_test.py` | JSON con `numero1` e `numero2` numerici. | Mock/dimostrazione separata; non montato nell'app backend principale. |

Il contratto `docs/api/openapi.yaml` descrive 12 operazioni `/api`; non include gli 8 endpoint aggiuntivi `/api/dati`. La documentazione menziona Prism come mock server, ma Prism non è un'app frontend/backend implementata nel workspace.

## 4. Database e modelli

### Connessione e sessioni

`backend/CollegamentoDB/collegamentoDB.py` crea un'unica istanza globale `db` di `DatabaseManager`. Il costruttore legge il `.env` accanto al modulo, costruisce un URL `postgresql+psycopg2`, crea l'engine SQLAlchemy e una `sessionmaker`. I router espongono `get_db()` come dependency FastAPI e chiudono la sessione nel `finally`; la pipeline usa una propria funzione `get_db_engine()`.

Il DDL v1.1 definisce 25 tabelle: 23 nello schema operativo `solidale` e 2 nello schema riservato `riservato`. Definisce inoltre le viste `solidale.v_impatto_mensile`, `solidale.v_copertura_turni`, `solidale.v_giacenza_scaduta` e `solidale.v_accuratezza_previsioni`.

Le aree dati comprendono punti e categorie, donatori e beneficiari pseudonimi, donazioni e righe, giacenze, scarti, distribuzioni, turni e assegnazioni, messaggi, segnalazioni, caricamenti, previsioni, rischi, sostituti suggeriti e trasferimenti suggeriti. `riservato` contiene `utente` e `anagrafica_riservata`.

### Mapping ORM

- `models/utente.py` mappa `riservato.utente`.
- `models/turni.py`, `models/volontario.py` e `models/__init__.py` sono vuoti.
- Le API operative usano per lo più SQL testuale parametrizzato tramite `sqlalchemy.text`, non mapping ORM per le tabelle `solidale`.

### Disallineamenti verificabili tra query runtime e schema SQL v1.1

Se il database è stato creato dal file `buby_solidale_schema_v1.1.sql`, questi riferimenti presenti nel codice non corrispondono ai nomi/colonne del DDL:

- `server_web.py` legge `giacenza.kg_stimato`, ma la tabella v1.1 non contiene tale colonna; l'unità è registrata in `giacenza.unita`.
- Le route turni leggono `assegnazione.probabilita_scoperto`; nel DDL la probabilità è in `solidale.rischio_assegnazione.probabilita`.
- La route scadenze usa `previsione.donato_kg`, `distribuito_kg` e `settimana_riferimento`; la tabella v1.1 espone `target`, `valore_previsto`, `periodo_inizio` e `periodo_fine`.
- La route impatto cerca `beneficiario.componenti`, `minori` e `attivo`; v1.1 definisce `n_componenti`, `n_minori` e `stato_scheda`.
- La route donazioni usa `categoria_prodotto.peso_medio_kg`, `donazione.nota`, `riga_donazione` e `storico_stato_donazione`; v1.1 definisce `peso_medio_pz_kg`, non ha `nota` su `donazione` e usa `donazione_riga` e `stato_donazione`.
- Le route caricamenti usano `percorso_staging`; v1.1 definisce `percorso_file`.

Questi punti richiedono un allineamento tra query e database reale prima di considerare funzionanti le route interessate; il contenuto del database remoto non è deducibile dal workspace.

## 5. Stato dei moduli incompleti e TODO

### Pronto nel codice

- App FastAPI con CORS, handler per `ApiError` e validazione request, e registrazione dei router `server` e `WRDati`.
- API per anagrafiche, scadenze, trasferimenti, turni, sostituzioni, impatto, messaggi, feedback, donazioni, caricamenti e segnalazioni.
- Modulo `WRDati` separa letture e scritture, usa sessioni comuni e valida i payload con Pydantic.
- Pipeline ETL Prefect implementa le fasi estrazione, normalizzazione, assert di validazione e caricamento SQL.
- Sono presenti script di pulizia per donazioni, magazzino, beneficiari e turni; sono presenti notebook per analisi e anonimizzazione.
- Sono presenti gli schemi DB versionati e un contratto OpenAPI documentato.

### Incompleto o non presente

- **Frontend:** directory vuota salvo `.gitkeep`; non ci sono pagine applicative, package manager, manifest o test.
- **Autenticazione:** esiste solo la funzione `esegui_login`; non è esposta come endpoint né collegata all'app FastAPI. `login.py` importa `bcrypt`, che non è elencato in `backend/requirements.txt`.
- **Upload Excel:** `POST /api/caricamenti` salva il file in `staging/` e registra stato `in_attesa`; nel codice backend non si trova un worker che elabori il file o aggiorni l'esito.
- **Pipeline:** il flow dipende da file Excel locali (anagrafiche, donazioni, giacenze/scarti e turni) che non fanno parte dell'albero del repository. Non esiste un requirements file separato per pipeline; `Prefect`, pandas e python-docx non sono dichiarati nel requirements backend. Anche il notebook spaCy installa il modello separatamente.
- **Contratto:** le API `/api/dati` sono implementate ma assenti dal contratto OpenAPI v0.2.
- **Test:** sono presenti prove manuali/script e assert negli script ETL; non si trova una suite pytest o una configurazione test condivisa.
- **Modelli ORM:** mapping applicativi per turni e volontari non implementati.

### TODO, note e incoerenze

- `backend/main.py` contiene un commento che rimanda a un futuro router login; il router è commentato e non esiste in `login/login.py`.
- Non risultano TODO/FIXME nel codice Python applicativo. La ricerca trova un TODO nel CSS generato di `contratto_api.html` e un `pass` in un esempio di `documentazione_database.md`.
- Alcuni readme descrivono una struttura precedente: ad esempio `login/readme` cita `models/utenti.py`, mentre il file presente è `models/utente.py`; il readme backend cita file e nomi di modelli non presenti.
- `backend/CollegamentoDB/test_chiamata.py` usa `from collegamentoDB import db` e una tabella `volontari`; nel repository il modulo è `CollegamentoDB/collegamentoDB.py` e lo schema v1.1 ha `solidale.volontario`.
- `main.py` configura CORS con origini, metodi e header wildcard e abilita credenziali; non c'è autenticazione HTTP attiva nel router principale.
- Il workflow Supabase esegue un ping schedulato: non è una pipeline di deploy né un job di elaborazione dei file caricati.
