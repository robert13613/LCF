# Schermate dell'app – contratto v0.2.3

Per Tommaso e Robert. L'app si organizza **per chi la usa**, perché la seconda richiesta del committente
chiede che donatori e volontari possano inserire e gestire da soli.

| Richiesta del committente | Dove si vede |
|---|---|
| R1 · Prevedere fabbisogni ed eccedenze per ridurre gli sprechi | Operatore › Scadenze (arrivi, quota equa, FEFO) e Suggerimenti (Salva-scadenze, equilibrio tra punti) |
| R2 · Donatori e volontari inseriscono donazioni e gestiscono i turni | Volontario (3 schermate), Donatore (2 schermate), Operatore › Turni e Donazioni |
| R3 · Impatto sociale con indicatori chiari (pasti, kg recuperati) | Operatore › Impatto, Donatore › Il nostro impatto |

Il contratto completo è in `docs/api/openapi.yaml` (aprilo con Prism o con Swagger per vedere gli esempi).

## Regole comuni

- Dopo il login si legge `ruolo` da `GET /api/auth/me` e si mostra **solo** il menu di quel ruolo.
- Selettore dei punti e "dati aggiornati al" vengono da `GET /api/anagrafiche` (`punti`, `settimane.ultima`):
  niente nomi o date scritti a mano.
- Termometro: **rosso = alto**, giallo = medio, verde = basso. È per **punto**, non per turno.
- Mai probabilità o percentuali accanto al nome di un volontario. Il nome compare solo per operatore e admin.
- Volontario e donatore usano l'app **dal telefono**: una colonna, pulsanti grandi, al massimo 2 tocchi per azione.
- Errori: tutte le risposte di errore hanno `errore.messaggio`, già scritto per l'utente: mostrarlo così com'è.

## Operatore (computer) – ruoli admin, operatore

| Schermata | Chiamate | Cosa mostra | Azioni |
|---|---|---|---|
| **Scadenze** (R1) | `GET /api/scadenze?punto=&settimana=` | in alto: kg previsti in arrivo con intervallo, persone servite e **copertura** (es. "riceve il 62% della sua parte"); sotto: lista FEFO con urgenza | cambio punto e settimana |
| **Turni** (R2) | `GET /api/turni?settimana=` · `GET /api/turni/{turno_id}/rinforzi` · `GET /api/assegnazioni/{id}/sostituti` · `POST /api/assegnazioni/{id}/sostituzione` | termometro per punto; turni con badge "da rinforzare"; aprendo un turno da rinforzare: i 3 volontari di **Chi attivare** con i motivi; un'assegnazione `scoperto` → sostituti | registra sostituzione |
| **Suggerimenti** (R1) | `GET /api/trasferimenti?settimana=` | `equilibrio_punti` come barre orizzontali (copertura per punto, linea a 1 = parte giusta); sotto i trasferimenti Salva-scadenze | copia il messaggio per i volontari |
| **Donazioni** (R2) | `GET /api/donazioni?stato=offerta` · `PATCH /api/donazioni/{id}` | nuove offerte dei donatori con prodotti e kg | accetta, rifiuta, ritiro programmato, ricevuta (con nota) |
| **Impatto** (R3) | `GET /api/impatto?da=&a=&punto=` | in grande: kg recuperati, pasti equivalenti, persone raggiunte; andamento mensile; blocchi volontari, Salva-scadenze, cosa dicono di noi | filtro periodo e punto |
| **Messaggi** | `GET /api/messaggi` · `GET /api/segnalazioni` | messaggi per categoria; segnalazioni aperte (comprese le assenze annunciate dai volontari, categoria `turno_scoperto`) | cambia stato segnalazione |

## Volontario (telefono) – ruolo volontario

Una sola chiamata per la schermata principale: `GET /api/miei-turni` (dal lunedì della settimana, 14 giorni).

| Schermata | Chiamate | Cosa mostra | Azioni |
|---|---|---|---|
| **I miei turni** | `miei_turni` | elenco per giorno: punto, fascia, orario, quanti siete in turno | "Non ci sarò" → schermata assenza |
| **Serve una mano** | `serve_una_mano` | turni scoperti o da rinforzare nei suoi punti; quelli con `consigliato = true` in cima con l'etichetta "Sei tra i consigliati" | **"Ci sono"** → `POST /api/turni/{turno_id}/adesione` (201: il turno passa in "I miei turni"; 409: mostra il messaggio) |
| **Non ci sarò** | `POST /api/assegnazioni/{id}/assenza` | conferma con motivo facoltativo (campo libero, max 300 caratteri) | "Avvisa il punto" → stato `scoperto`, l'operatore lo vede nelle segnalazioni |

Dopo ogni azione ricaricare `GET /api/miei-turni`.

## Donatore (telefono) – ruolo donatore

| Schermata | Chiamate | Cosa mostra | Azioni |
|---|---|---|---|
| **Offri una donazione** | `GET /api/anagrafiche` · `POST /api/donazioni` | modulo: punto, data di consegna o ritiro, righe (categoria, prodotto, quantità, kg o pezzi), nota | "Invia offerta": il `donatore_id` lo mette il backend dal token, non va mandato |
| **Le mie donazioni** | `GET /api/donazioni` | le sue donazioni con lo stato (offerta, accettata, ritiro programmato, ricevuta, rifiutata) | – |
| **Il nostro impatto** | `GET /api/impatto` | gli stessi numeri grandi dell'operatore (kg, pasti, persone), senza i blocchi interni | – |
