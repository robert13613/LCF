# Buby Solidale

Applicazione web per la rete solidale di Buby Group: raccoglie eccedenze alimentari e beni di prima necessità
da aziende e donatori e li distribuisce in 7 punti di ritiro con l'aiuto dei volontari.
Il progetto unisce il team Data & AI (DAI: dati, modelli, testi) e il team Web Solutions Architecture
(WSA: database, API, interfaccia).

## Le tre richieste del committente

| Richiesta | Come la copre l'app |
|---|---|
| **1. Prevedere fabbisogni ed eccedenze per ridurre gli sprechi** | previsione dei kg in arrivo per punto con intervallo; quota equa e copertura di ogni punto (squilibri tra punti); lista FEFO delle scadenze; Salva-scadenze (trasferimenti suggeriti tra punti) |
| **2. Rendere semplice a donatori e volontari inserire donazioni e gestire i turni** | il donatore offre una donazione e ne segue lo stato; il volontario vede i suoi turni, si inserisce dove serve una mano ("Ci sono") e avvisa se non può esserci; l'operatore vede i turni a rischio (termometro) e chi attivare |
| **3. Misurare l'impatto sociale con indicatori chiari** | kg recuperati, pasti equivalenti, persone raggiunte, ore e turni dei volontari, effetto di Salva-scadenze, cosa dicono di noi |

Ruoli dell'app: `admin`, `operatore`, `volontario`, `donatore`.

## Struttura del repository

| Cartella | Contenuto |
|---|---|
| `backend/` | API in Python (FastAPI) sul database PostgreSQL; `backend/modelli/` contiene i modelli e il passo settimanale |
| `frontend/` | Interfaccia in React (Vite) |
| `pipeline/` | Pulizia e caricamento dei dati del committente nel database (Prefect) |
| `classificazione_messaggi_backend/` | Classificatore dei messaggi (6 categorie) |
| `db/` | Migrazioni da lanciare sul database esistente |
| `docs/api/` | Contratto API (`openapi.yaml`) e una query per ogni endpoint (`query_contratto.sql`) |
| `docs/schema/` | Schema del database (v1.0, v1.1) e diagramma |
| `docs/frontend/` | Schermate per ruolo, con le chiamate API di ciascuna |

## Installazione e avvio

Servono Python 3.12 o più recente, Node.js 20 o più recente e un database PostgreSQL 15 o più recente
(il progetto usa Supabase).

### 1. Database

Su un database **nuovo e vuoto**, in quest'ordine:

```bash
psql "$DATABASE_URL" -f docs/schema/buby_solidale_schema_v1.1.sql
psql "$DATABASE_URL" -f db/migrazione_rischio_turno.sql
psql "$DATABASE_URL" -f db/migrazione_contratto_v0_2_2.sql
psql "$DATABASE_URL" -f db/migrazione_contratto_v0_2_3.sql
psql "$DATABASE_URL" -f db/migrazione_contratto_v0_2_4.sql
```

Sul database Supabase già in uso **non** si rilancia lo schema: si lanciano solo le migrazioni che mancano
(sono idempotenti, si possono rilanciare senza danni).

I dati si caricano con la pipeline (passo 4). I file del committente restano sul computer di chi la lancia:
non vanno mai nel repository.

### 2. Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate            # su Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Creare il file `backend/CollegamentoDB/.env` (escluso da git, non va mai caricato) con queste variabili:

| Variabile | Cosa mettere |
|---|---|
| `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME` | connessione al database |
| `JWT_SECRET` | stringa casuale lunga (almeno 32 caratteri), **obbligatoria** |
| `JWT_EXPIRE_MINUTES` | durata del login, facoltativa (480 se manca) |
| `DATA_RIFERIMENTO` | facoltativa: data da considerare "oggi" nell'area volontario e settimana di default di turni, scadenze e trasferimenti (vuota = oggi / ultima settimana nel DB) |

Avvio:

```bash
python main.py
```

Le API rispondono su `http://localhost:8000`; la documentazione interattiva è su `http://localhost:8000/docs`.

**Account.** Gli account stanno in `riservato.utente` e li crea l'admin. La password si salva con bcrypt:

```bash
python -c "import bcrypt, getpass; print(bcrypt.hashpw(getpass.getpass().encode(), bcrypt.gensalt()).decode())"
```

```sql
INSERT INTO riservato.utente (email, password_hash, ruolo, soggetto_id)
VALUES ('volontario@esempio.it', '<hash>', 'volontario', 'V008');
```

`soggetto_id` è il codice della persona nei dati: `V..` per un volontario, `D..` per un donatore,
vuoto per admin e operatori.

Gli account della demo (admin, operatrice, V008, V022, D001) si creano con
`python -m login.crea_utenti_demo`, che chiede la password da tastiera e salva solo l'hash.

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

L'interfaccia si apre su `http://localhost:5173` e usa le API del backend su `http://localhost:8000`.

### 4. Pipeline dei dati

Dalla cartella `pipeline/`, con i file Excel del committente nella stessa cartella e la connessione al database
in un file `.env` (`DATABASE_URL`):

```bash
pip install prefect pandas openpyxl sqlalchemy psycopg2-binary python-dotenv
python flow.py
```

### 5. Ogni lunedì: il passo dei modelli

Dopo il caricamento delle giacenze del lunedì, dalla cartella `backend/`:

```bash
python -m modelli.passo_settimanale --settimana 2026-07-13
```

Scrive le previsioni degli arrivi, il rischio dei turni, chi attivare, i sostituti per ogni assegnazione e
i trasferimenti Salva-scadenze per quella settimana. Dettagli in `backend/modelli/README.md`.

**Demo su una settimana passata.** Con `DATA_RIFERIMENTO=2026-07-13` nel `.env` l'app vive quel lunedì.
Dalla cartella `backend/`:

```bash
python -m modelli.demo prepara --settimana 2026-07-13   # turni da quel lunedì in poi tornano "pianificato"
python -m modelli.demo azzera                           # dopo ogni prova: toglie quello fatto in diretta
python -m modelli.demo ripristina                       # dopo la demo: database com'era prima
```

`prepara` salva l'esito reale dei turni nello schema `demo` e lancia il passo settimanale; lo storico prima
del lunedì non viene toccato.

### 6. Test

```bash
cd backend
python -m pytest login WRDati server -q
```

I test di `server/test_area_utenti.py` girano sul database del `.env` e si saltano se non è raggiungibile.

## Come contribuire

1. Crea un branch da `main` per la tua modifica (per esempio `feature/wsa-schermata-turni`).
2. Rispetta il contratto API in `docs/api/openapi.yaml`; se serve cambiarlo, aggiorna anche `query_contratto.sql`
   e scrivi la migrazione in `db/`.
3. Apri una Pull Request che descrive cosa cambia e come l'hai verificato.

⚠️ **Regola tassativa sui dati personali (GDPR)** ⚠️
**È vietato caricare nel repository dati reali, anagrafiche in chiaro, email o file forniti dal committente.**

- Il codice lavora solo su dati pseudonimizzati (schema `solidale`) o su dati di prova.
- File con nomi, telefoni, dati sulla salute o credenziali restano sul proprio computer e non vanno mai in Git
  (`.env` e `*.csv` sono già esclusi).
