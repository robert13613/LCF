# Contratto API – versione 0.2.1

Il contratto tra team dati (DAI) e team web (WSA): quali richieste fa l'app, con quali parametri,
e quali campi riceve (nome, tipo, unità). Si congela dopo l'approvazione di Mattia e Tommaso (card W1-09).

## Come leggerlo

- **Il modo più semplice**: scaricare `contratto_api.html` e aprirlo con doppio clic. Si apre nel browser,
  funziona anche senza internet, ha il menu a sinistra per schermata e gli esempi di risposta a destra.
- **Per chi lavora sul codice**: aprire https://editor.swagger.io, menu File → Import file → `openapi.yaml`.
- **Per commentare**: aprire una Issue su GitHub con titolo `Contratto: <richiesta>` (es. `Contratto: GET /api/turni`),
  oppure un commento sulla card W1-09 in Trello. Le modifiche al file le fa solo Alberto.

## File

| File | A cosa serve | Chi lo usa |
|---|---|---|
| `openapi.yaml` | Il contratto: 17 operazioni, autenticazione, campi, tipi, unità ed esempi. **È il file che fa fede** | tutti |
| `contratto_api.html` | Versione leggibile generata da `openapi.yaml` (non si modifica a mano) | tutti |
| `query_contratto.sql` | Una query SQL per richiesta, che restituisce già il JSON del contratto | Mattia (backend) |

Lo schema del database a cui si riferisce il contratto è `docs/schema/buby_solidale_schema_v1.1.sql`.

## Le 17 operazioni

Tutte le operazioni `/api` richiedono un token Bearer, eccetto il login. Le credenziali
si inviano a `POST /api/auth/login`; il token restituito va passato nell'header
`Authorization: Bearer <access_token>`. `GET /api/auth/me` restituisce l'utente associato.

| Schermata | Richiesta | Cosa restituisce |
|---|---|---|
| Tutte | `GET /api/anagrafiche` | punti, categorie, settimane disponibili |
| Scadenze | `GET /api/scadenze?punto=PR03&settimana=2026-10-26` | lista FEFO con urgenza e previsione della settimana dopo |
| Scadenze | `GET /api/trasferimenti?settimana=` | trasferimenti suggeriti e messaggio per i volontari (Salva-scadenze) |
| Turni | `GET /api/turni?punto=&settimana=` | probabilità e indicazione di rinforzo per turno, termometro per punto |
| Turni | `GET /api/assegnazioni/T04425/sostituti` | classifica dei sostituti |
| Turni | `POST /api/assegnazioni/T04425/sostituzione` | registra il sostituto |
| Impatto | `GET /api/impatto?da=2025-09&a=2026-10&punto=` | totali e serie mensile, con le ipotesi |
| Messaggi | `GET /api/messaggi?categoria=&punto=&pagina=` | messaggi anonimizzati e classificati, con sentiment e blocco "soddisfazione" (voto medio e distribuzione 1–5) |
| Form donazione | `POST /api/donazioni` | crea una donazione con stato "offerta" |
| Form feedback | `POST /api/feedback` | salva un feedback: chi lo dà, voto 1–5, punto e commento facoltativi |
| Segnalazioni | `GET /api/segnalazioni` | elenca le segnalazioni, facoltativamente filtrate per stato |
| Segnalazioni | `POST /api/segnalazioni` | crea una segnalazione |
| Segnalazioni | `PATCH /api/segnalazioni/{segnalazione_id}` | aggiorna lo stato di una segnalazione |
| Form giacenze | `POST /api/giacenze` | inserisce o aggiorna la giacenza per data, punto e categoria |
| Form scarti | `POST /api/scarti` | registra uno scarto validando categoria, causale e operatore |

## Come si usa nello sviluppo

- **Server di risposte finte** (frontend, card W2-12): `npx @stoplight/prism-cli mock openapi.yaml`.
  Le richieste a `http://127.0.0.1:4010/api/...` rispondono con gli esempi del contratto. I numeri degli esempi sono illustrativi.
- **Backend** (FastAPI): ogni richiesta esegue la sua query di `query_contratto.sql` con i parametri e restituisce il JSON.
- **Rigenerare la versione leggibile** dopo una modifica: `npx @redocly/cli build-docs openapi.yaml -o contratto_api.html`.

## Verifiche fatte

- `openapi.yaml` è una specifica OpenAPI 3.0 valida.
- Le colonne usate dalle nuove query sono state confrontate con lo schema v1.1; i flussi delle due route
  sono stati verificati con sessioni database simulate. L'esecuzione SQL su un PostgreSQL reale resta da fare.
- Le giacenze sono uniche per data, punto e categoria; il `kg_stimato` restituito dall'API è derivato dall'unità,
  perché non è una colonna delle tabelle `solidale.giacenza` e `solidale.scarto`.
- I ruoli `operatore` e `admin` possono vedere i nomi dei volontari e le note degli operatori.
- Prism parte dal file e risponde con gli esempi; rifiuta le richieste senza i parametri obbligatori.

## Regole

Dopo l'approvazione (card W1-09) il contratto si congela (tag `v1.0` nel repository). Da lì nomi, tipi e unità dei campi
non cambiano senza l'accordo di Alberto e Mattia.
