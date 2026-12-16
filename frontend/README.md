# Frontend — Buby Solidale

Frontend React + Vite con autenticazione JWT, aree protette per ruolo e schermate operative. Questa documentazione descrive lo stato effettivo del codice presente in `frontend/`.

## Struttura e architettura

```text
src/
├── main.jsx                         # Router, redirect della root e composizione delle pagine
├── components/
│   ├── ProtectedRoute.jsx           # Autenticazione e autorizzazione RBAC
│   ├── RoleLayout.jsx               # Barra superiore/menu adattivi per ruolo
│   └── RoleLayout.css
├── context/
│   └── AuthContext.jsx              # Sessione, utente, token, login/logout
├── pages/
│   ├── Login/Login.jsx              # Login e redirect in base al ruolo
│   ├── Home/Home.jsx                # Area generale per gli altri ruoli
│   ├── Scadenze/Scadenze.jsx        # Scadenze R1
│   ├── Impatto/Impatto.jsx          # Impatto R3
│   └── MieiTurni/
│       ├── MieiTurni.jsx            # Area volontario R2
│       └── MieiTurni.css
├── services/
│   ├── apiClient.js                 # Fetch JSON, Bearer token e gestione errori
│   ├── authApi.js                   # Login e profilo autenticato
│   ├── adminApi.js                  # Chiamate delle schermate amministrative
│   └── volontarioApi.js             # Turni e segnalazione assenza
└── styles/index.css                 # Reset e stili globali
```

`main.jsx` definisce le rotte e il redirect della root; `ProtectedRoute.jsx` applica le autorizzazioni (ruoli confrontati senza distinzione tra maiuscole e minuscole); `Login.jsx` porta l'utente nell'area coerente col ruolo; `RoleLayout.jsx` seleziona menu, badge, identità e uscita in base al ruolo. Il menu del volontario è costruito da una lista di voci configurabile, così da poter aggiungere nuove pagine senza cambiare la struttura del layout.

## Rotte e controllo accessi (RBAC)

| Rotta | Accesso | Comportamento |
|---|---|---|
| `/` | Pubblico / sessione esistente | Non autenticato: apre il login; già autenticato: `admin` → `/scadenze`, `volontario` → `/miei-turni`, altri ruoli → `/home`. |
| `/login` | Pubblico | Form di accesso; dopo il login applica gli stessi redirect per ruolo. |
| `/miei-turni` | **Solo `volontario`** | Non autenticato → `/login`; `admin` non autorizzato → `/scadenze`; ogni altro ruolo non autorizzato → `/home`. |
| `/scadenze` | `admin`, `operatore` | Gli altri ruoli non autorizzati vengono inviati alla propria area generale (`/home`), salvo `admin`. |
| `/impatto` | `admin`, `operatore`, `donatore` | Route protetta per i ruoli indicati. |
| `/home` | Qualsiasi utente autenticato | Area generale. |

`GET /api/auth/me` restituisce direttamente l'oggetto utente, non un wrapper `utente`: `id`, `email`, `ruolo`, `soggetto_id`. Login e sessione usano questo profilo per popolare i redirect e l'identità nella barra superiore.

## I miei turni (R2) — ruolo volontario

La pagina mostra il saluto e l'identificativo personale, il conteggio dei prossimi turni e dei turni passati negli ultimi 28 giorni. Ricerca per nome/codice del punto e filtro per stato aggiornano immediatamente entrambe le liste. Ogni card mostra data, punto di distribuzione, fascia/orario e stato; per i turni futuri le ore pianificate sono ricavate dall'intervallo orario se non sono fornite dall'API. Il contratto attuale non restituisce ore effettive né ore pianificate su `miei_turni`: nello storico le ore effettive sono quindi indicate come non rilevate e le pianificate vengono calcolate quando possibile.

Per un turno futuro in stato attivo (`pianificato`, `coperto` o `parziale`) è disponibile **Non ci sarò**. Il dialog richiede un motivo non vuoto (massimo 300 caratteri lato UI), permette di annullare o confermare e mostra gli errori restituiti dal backend. Alla conferma accettata, la card passa a **Assenza segnalata** e mostra il motivo inserito. Il backend corrente accetta il motivo come facoltativo; la pagina applica intenzionalmente la validazione obbligatoria richiesta dall'interfaccia.

Le due sezioni mostrano stati vuoti distinti quando non ci sono turni futuri o turni recenti, anche dopo aver applicato i filtri. Se il caricamento fallisce per errore di rete o HTTP 5xx viene usato un dataset dimostrativo conforme alla forma del contratto, con il banner **Dati dimostrativi**. Errori 4xx (ad esempio token o ruolo non validi) non attivano il mock e vengono mostrati come errori.

### Endpoint API usati

Endpoint e campi verificati in `backend/server/area_utenti.py`, `backend/login/login.py`, `backend/login/autenticazione.py` e `docs/api/openapi.yaml` (contratto v0.2.3):

| Metodo e path | Parametri / payload | Risposta e gestione |
|---|---|---|
| `GET /api/miei-turni` | Bearer JWT; `dal` (data ISO, opzionale), `giorni` (1–28, default 14). Il servizio richiede finestre di 28 giorni: una da 27 giorni fa per lo storico e una da oggi per i prossimi turni; unisce le assegnazioni senza duplicati. | JSON con `volontario_id`, `punto_preferito_id`, `dal`, `al`, `miei_turni` e `serve_una_mano`. Ogni elemento in `miei_turni` include `turno_id`, `punto_id`, `data`, `fascia`, `ora_inizio`, `ora_fine`, `assegnazione_id`, `stato`, `in_turno`. I record passati entro gli ultimi 28 giorni e quelli da oggi in avanti sono normalizzati in liste separate. Nessun risultato è uno stato vuoto, non un errore. Mock solo su rete/5xx. |
| `POST /api/assegnazioni/{assegnazione_id}/assenza` | `assegnazione_id` nel formato `T` + 5 cifre; JSON `{ "motivo": "..." }`. Il backend dichiara il body facoltativo e limita il motivo a 300 caratteri; la UI lo rende obbligatorio. | `200`: `assegnazione` aggiornata a `stato: scoperto` e `segnalazione_id`. Errori `403`, `404`, `422` mostrano il messaggio API; nessun mock per l'invio. |
| `GET /api/auth/me` | Bearer JWT; nessun parametro o body. | Oggetto profilo diretto: `{ id, email, ruolo, soggetto_id }`. Per i volontari `ruolo` è `volontario` e `soggetto_id` identifica il profilo `V…`. |

`GET /api/miei-turni` non espone un campo nome del punto o campi delle ore: il frontend presenta il `punto_id`, usa le ore del turno quando presenti nell'eventuale risposta estesa, altrimenti calcola la durata dall'orario. Le date ricevute dal contratto sono `AAAA-MM-GG`.

## Pagine e stato avanzamento

| Ruolo | Pagine completate nel frontend |
|---|---|
| Admin | Scadenze R1, Impatto R3 |
| Volontario | I miei turni R2 |
| Operatore | Scadenze R1 e Impatto R3 condivise; altre aree non completate in questo frontend |
| Donatore | Impatto R3 condiviso; flussi donazioni non implementati in questo frontend |

## Verifica manuale locale dei ruoli

1. Avviare il backend e il frontend secondo la configurazione locale del progetto; effettuare il login con un account attivo avente `ruolo = volontario` e `soggetto_id` associato a un codice `V…`.
2. Verificare che il login e la visita a `/` con sessione valida aprano `/miei-turni`; controllare menu **I miei turni**, badge **Volontario**, identità/email, pulsante **Esci**, filtri e liste.
3. Aprire `/miei-turni` con un account `admin`: la rotta deve reindirizzare a `/scadenze`. Con un account autenticato di altro ruolo deve reindirizzare a `/home`; senza sessione deve reindirizzare a `/login`.
4. Su un turno futuro attivo provare ad aprire **Non ci sarò**, inviare un motivo vuoto (non deve essere accettato), annullare e poi confermare un motivo. La card deve mostrare lo stato **Assenza segnalata**.
5. Verificare separatamente liste vuote e filtri; simulare offline/HTTP 5xx per controllare il banner dimostrativo e un errore 4xx per verificare che non venga mostrato il mock.

## Sviluppo e build

Schermate aggiunte per la demo del 18/12:
- **Turni** (`/turni`, operatore e admin): termometro per punto, turni da rinforzare, "Chi attivare" (`/api/turni/{id}/rinforzi`), "Trova sostituto" e "Sostituisci" (`/api/assegnazioni/{id}/sostituti` e `/sostituzione`).
- **Nuova donazione** (`/nuova-donazione`) e **Le mie donazioni** (`/le-mie-donazioni`) per il donatore (`POST` e `GET /api/donazioni`).
Punti e categorie arrivano da `/api/anagrafiche` (`services/anagraficheApi.js`, una chiamata per sessione).

Script disponibili: `npm run dev`, `npm run build`, `npm run lint`. L'URL API è impostato tramite `VITE_API_URL` (fallback locale `http://localhost:8000`). Le chiamate protette usano il Bearer token salvato nella sessione. Il layout usa griglie auto-fit e flex-wrap, con larghezze fluide e breakpoint responsive.

La configurazione del container e del reverse proxy resta nei file già presenti; questo README non modifica la configurazione di deploy. Non inserire credenziali reali nel repository.
