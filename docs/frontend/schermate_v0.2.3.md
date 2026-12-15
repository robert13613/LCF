# Schermate del frontend — stato di implementazione

Questo inventario distingue il contratto funzionale previsto dal codice effettivamente presente in `frontend/`. Il contratto API completo resta in `docs/api/openapi.yaml`.

| Richiesta | Stato nel frontend |
|---|---|
| R1 · Prevedere fabbisogni ed eccedenze | Admin: Scadenze R1 implementata; i flussi aggiuntivi e le altre schermate operative vanno considerati separatamente. |
| R2 · Donatori e volontari | Volontario: I miei turni R2 implementata. Flussi “Serve una mano” e donazioni non implementati nel frontend corrente. |
| R3 · Impatto sociale | Admin: Impatto R3 implementata. |

## Regole comuni effettive

- Il profilo autenticato viene letto da `GET /api/auth/me`; la risposta è direttamente `{ id, email, ruolo, soggetto_id }`.
- `ProtectedRoute` applica l'accesso per ruolo in confronto case-insensitive e il layout presenta il menu relativo al ruolo.
- Gli errori JSON del backend in forma `errore.messaggio` sono mostrati dalla UI.
- Le pagine sono responsive e usano flex-wrap/griglie fluide; i flussi per volontario sono utilizzabili anche su schermi stretti.

## Schermate frontend implementate

| Schermata | Ruolo | API | Funzionalità presenti |
|---|---|---|---|
| Scadenze R1 | Admin, operatore | `GET /api/scadenze`, `GET /api/trasferimenti` | Scadenze, giacenze e trasferimenti secondo il codice della schermata. |
| Impatto R3 | Admin, operatore, donatore | `GET /api/impatto` | Indicatori e dati di impatto secondo il codice della schermata. |
| I miei turni R2 | Solo volontario | `GET /api/miei-turni`, `POST /api/assegnazioni/{assegnazione_id}/assenza` | KPI, filtro testo/stato, prossimi turni, storico di 28 giorni e segnalazione assenza con motivo obbligatorio nella UI. |

## Volontario — I miei turni R2

La pagina chiama `GET /api/miei-turni` con `dal` e `giorni` entro il limite del backend. Il servizio recupera una finestra storica e una futura (28 giorni ciascuna) e unisce gli elementi per `assegnazione_id`, poi li separa per data locale in prossimi turni e turni passati degli ultimi 28 giorni. Il contratto restituisce i turni assegnati in `miei_turni` con `turno_id`, `punto_id`, `data`, `fascia`, `ora_inizio`, `ora_fine`, `assegnazione_id`, `stato` e `in_turno`; `serve_una_mano` è disponibile nella risposta ma non viene presentato come flusso UI in questa versione.

Le ore non fanno parte dei campi attuali di `miei_turni`: la durata pianificata viene calcolata dall'orario quando possibile e le ore effettive nello storico sono indicate come non rilevate. Un turno futuro attivo consente di aprire il modulo **Non ci sarò**. La UI richiede un motivo non vuoto, mentre il backend accetta `motivo` come facoltativo e con massimo 300 caratteri. Dopo il POST riuscito viene mostrato lo stato locale **Assenza segnalata** con il motivo. Le liste vuote hanno messaggi distinti; fallback mock soltanto per rete/5xx e banner informativo, mai per risposte 4xx.

`POST /api/assegnazioni/{assegnazione_id}/assenza` richiede un ID assegnazione `T` seguito da cinque cifre e accetta `{ "motivo": "..." }`. In caso di successo il backend restituisce l'assegnazione con `stato: scoperto` e `segnalazione_id`.

## Redirect e verifica RBAC

- Login volontario oppure visita a `/` con sessione volontario: `/miei-turni`.
- Accesso non autenticato a `/miei-turni`: `/login`.
- Accesso a `/miei-turni` come admin: `/scadenze`; ogni altro ruolo: `/home`.
- Per la checklist dettagliata e i passaggi del flusso assenza, consultare `frontend/README.md`.
