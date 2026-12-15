from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score
from sklearn.model_selection import GridSearchCV, TimeSeriesSplit

from modelli.addestra import costruisci_pipeline_arrivi, costruisci_pipeline_turni
from modelli.features import (
    VARIABILI_ARRIVI,
    VARIABILI_TURNI,
    costruisci_variabili_arrivi,
    costruisci_variabili_turni,
)

DIR_DATI = Path(__file__).resolve().parent.parent / "dati_nuovi"


def verifica_wape_arrivi() -> float:
    don = pd.read_csv(DIR_DATI / "donazione.csv")
    righe = pd.read_csv(DIR_DATI / "donazione_riga.csv")
    t = costruisci_variabili_arrivi(don, righe)

    settimane_test = sorted(t[t["settimana"] >= "2024-11-04"]["settimana"].unique())
    preds = []
    for s in settimane_test:
        allen = t[t["settimana"] < s]
        prova = t[t["settimana"] == s].copy()
        m = costruisci_pipeline_arrivi().fit(allen[VARIABILI_ARRIVI], allen["donati"])
        prova["prev"] = np.clip(m.predict(prova[VARIABILI_ARRIVI]), 0.0, None)
        preds.append(prova)

    res = pd.concat(preds, ignore_index=True)
    wape = float(np.abs(res["donati"] - res["prev"]).sum() / res["donati"].sum())
    print(f"WAPE arrivi (backtest 104 sett.): {wape:.3f} ({wape*100:.1f}%)")
    return wape


def verifica_prauc_turni() -> float:
    turno = pd.read_csv(DIR_DATI / "turno.csv")
    t = costruisci_variabili_turni(turno)
    t["mese"] = t["data"].dt.to_period("M")
    mesi_test = pd.period_range("2024-11", "2026-10", freq="M")

    modello_corrente = None
    preds = []
    for i, mese in enumerate(mesi_test):
        allen = t[t["mese"] < mese]
        prova = t[t["mese"] == mese].copy()
        if i % 2 == 0:
            ricerca = GridSearchCV(
                costruisci_pipeline_turni(),
                {"m__C": [0.1, 1, 10]},
                cv=TimeSeriesSplit(n_splits=3),
                scoring="average_precision",
                n_jobs=-1,
            )
            ricerca.fit(allen[VARIABILI_TURNI], allen["assenza"])
            modello_corrente = ricerca.best_estimator_
        prova["prob"] = modello_corrente.predict_proba(prova[VARIABILI_TURNI])[:, 1]
        preds.append(prova)

    res = pd.concat(preds, ignore_index=True)
    pr_auc = float(average_precision_score(res["assenza"], res["prob"]))
    print(f"PR-AUC turni (backtest nov 2024 - ott 2026): {pr_auc:.3f}")
    return pr_auc


if __name__ == "__main__":
    w = verifica_wape_arrivi()
    p = verifica_prauc_turni()
    assert round(w, 3) == 0.382, f"WAPE inattesa: {w:.3f}"
    assert round(p, 3) == 0.426, f"PR-AUC inattesa: {p:.3f}"
    print("TUTTI I TEST SUPERATI: WAPE=38.2%, PR-AUC=0.426!")