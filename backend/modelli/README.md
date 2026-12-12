# modelli/

Funzioni dei modelli che il backend importa e chiama. Non vanno confuse con `models/`, che contiene i modelli ORM delle tabelle.

| File | Cosa fa | Tabella che riempie | Chi |
|---|---|---|---|
| `sostituti.py` | Chi attivare per un turno scoperto o da rinforzare (regole, nessun .joblib) | `sostituto_suggerito` | Alberto |
| `salva_scadenze.py` | Trasferimenti suggeriti ogni lunedì (regole con vincoli, nessun .joblib) | `trasferimento_suggerito` | Alberto |
| `scrivi_rinforzi.py` | Passo della pipeline: per i turni `da_rinforzare` della settimana calcola Chi attivare e lo scrive (da lanciare dopo `rischio_turno`): `python -m modelli.scrivi_rinforzi --settimana 2026-07-13` | `rinforzo_suggerito` | Alberto |
| `verifica_sostituti_scadenze.py` | Controlla che gli script diano gli stessi numeri dei notebook | – | Alberto |
| `previsione_mensile.py` | Kg donati e scartati del mese per tutta la rete (stesso mese dell'anno prima × andamento; un calcolo, nessun .joblib). Errore 14,8% donati, 28,7% scarti. Per report e presentazione, non mostrato nell'app | – | Alberto |
| `variabili.py`, `addestra.py`, `previsione_arrivi.py`, `turni_rinforzare.py`, `*.joblib` | Previsione arrivi e turni da rinforzare | `previsione`, rischio turni | Fabio (W3-07) |

Uso e colonne richieste sono scritti in testa a ogni file.

Verifica (dalla cartella `backend/`, con i csv di "dati nuovi"):

```bash
python -m modelli.verifica_sostituti_scadenze "<cartella con i csv>"
```

Risultato atteso: `11/11 controlli superati`.

Previsione mensile (stessi csv):

```python
from modelli import previsione_mensile as pm
pm.backtest(scarti)   # {'per_punto': 0.565, 'totale_rete': 0.287}
pm.prevedi_mese(scarti, '2026-11')
```

Servono `pandas` e `numpy` in `requirements.txt`.
