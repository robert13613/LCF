# modelli/

Funzioni dei modelli che il backend importa e chiama. Non vanno confuse con `models/`, che contiene i modelli ORM delle tabelle.

## Ogni lunedì: il passo settimanale

Un solo comando, dalla cartella `backend/`, dopo che le giacenze del lunedì sono state caricate:

```bash
python -m modelli.passo_settimanale --settimana 2026-07-13
```

Scrive, usando solo i dati precedenti al lunedì:

| Passo | Tabella | Da dove |
|---|---|---|
| 1. kg previsti in arrivo per punto, con intervallo 10–90% | `previsione` (target `donato_kg`) | Ridge S (`features.py`, `addestra.py`) |
| 2. probabilità di assenza per turno, `da_rinforzare` ≥ `soglia_rischio_alto` | `rischio_turno` | logistica S (`features.py`, `addestra.py`) |
| 3. Chi attivare per i turni da rinforzare | `rinforzo_suggerito` | `scrivi_rinforzi.py` → `sostituti.py` |
| 3b. sostituti per ogni assegnazione della settimana (5 per assegnazione; l'API ne mostra 3 ancora liberi) | `sostituto_suggerito` | `scrivi_sostituti.py` → `sostituti.py` |
| 4. trasferimenti Salva-scadenze | `trasferimento_suggerito` | `salva_scadenze.py` |
| 5. valore reale delle previsioni delle settimane concluse | `previsione.valore_reale` | donazioni registrate |

I due modelli vengono riaddestrati ogni volta sullo storico precedente al lunedì (pochi secondi), quindi il
passo è corretto anche su una settimana passata. Con `--modelli-salvati` usa i `.joblib` di `addestra.py`
(addestrati su tutto lo storico): solo per la settimana successiva all'ultimo dato. Si può rilanciare:
sostituisce i risultati della stessa settimana (i trasferimenti già gestiti dagli operatori restano).

Verificato sul database con i dati reali, settimana del 13/07/2026: arrivi identici al backtest (7/7),
gli stessi 9 turni da rinforzare su 22, gli stessi 5 trasferimenti (127,6 kg), 27 suggerimenti di Chi attivare,
375 sostituti (75 assegnazioni × 5).

## File

| File | Cosa fa | Tabella che riempie | Chi |
|---|---|---|---|
| `passo_settimanale.py` | Il passo del lunedì descritto sopra (W4-04) | tutte le tabelle sopra | Alberto |
| `features.py`, `addestra.py`, `previsione.py` | Variabili, addestramento e previsione di arrivi (Ridge S) e turni da rinforzare (logistica S) | – (li usa il passo settimanale) | Fabio |
| `modello_arrivi.joblib`, `modello_turni.joblib` | Modelli addestrati su tutto lo storico (`python -m modelli.addestra`) | – | Fabio |
| `verifica_backtest.py` | Rifà il backtest: deve dare WAPE 38,2% e PR-AUC 0,426 | – | Fabio |
| `sostituti.py` | Chi attivare per un turno scoperto o da rinforzare (regole, nessun .joblib) | `sostituto_suggerito` | Alberto |
| `scrivi_rinforzi.py` | Chi attivare per i turni `da_rinforzare` di una settimana (passo 3) | `rinforzo_suggerito` | Alberto |
| `scrivi_sostituti.py` | Sostituti per le assegnazioni di una settimana (passo 3b, W4-18) | `sostituto_suggerito` | Alberto |
| `demo.py` | Database pronto per la demo su una settimana passata: `prepara`, `azzera` dopo ogni prova, `ripristina` (W4-17, W4-20) | schema `demo` | Alberto |
| `salva_scadenze.py` | Trasferimenti suggeriti ogni lunedì (regole con vincoli, nessun .joblib) | `trasferimento_suggerito` | Alberto |
| `verifica_sostituti_scadenze.py` | Controlla che gli script diano gli stessi numeri dei notebook | – | Alberto |
| `previsione_mensile.py` | Kg donati e scartati del mese per tutta la rete (stesso mese dell'anno prima × andamento). Errore 14,8% donati, 28,7% scarti. Per report e presentazione, non mostrato nell'app | – | Alberto |

Uso e colonne richieste sono scritti in testa a ogni file.

## Verifiche

Dalla cartella `backend/`. I dati reali non sono nel repository: i csv di "dati nuovi" vanno messi in
`backend/dati_nuovi/` (la cartella è esclusa da git).

```bash
python -m modelli.verifica_backtest                               # WAPE 38,2%, PR-AUC 0,426
python -m modelli.verifica_sostituti_scadenze backend/dati_nuovi  # 11/11 controlli superati
```

Previsione mensile (stessi csv):

```python
from modelli import previsione_mensile as pm
pm.backtest(scarti)   # {'per_punto': 0.565, 'totale_rete': 0.287}
pm.prevedi_mese(scarti, '2026-11')
```
