import argparse
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.model_selection import GridSearchCV, TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from modelli.features import (
    CATEGORICHE_TURNI,
    VARIABILI_ARRIVI,
    VARIABILI_TURNI,
    costruisci_variabili_arrivi,
    costruisci_variabili_turni,
)

DIR_MODELLI = Path(__file__).resolve().parent
DEFAULT_DATI = DIR_MODELLI.parent / "dati_nuovi"


def costruisci_pipeline_arrivi() -> Pipeline:
    prep = ColumnTransformer(
        [("p", OneHotEncoder(handle_unknown="ignore"), ["punto_id"])],
        remainder="passthrough",
    )
    return Pipeline([
        ("prep", prep),
        ("scala", StandardScaler(with_mean=False)),
        ("m", Ridge(alpha=1.0)),
    ])


def costruisci_pipeline_turni() -> Pipeline:
    prep = ColumnTransformer(
        [("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICHE_TURNI)],
        remainder="passthrough",
    )
    return Pipeline([
        ("prep", prep),
        ("scala", StandardScaler()),
        ("m", LogisticRegression(max_iter=2000)),
    ])


def addestra_tutto(cartella_dati: str | Path = DEFAULT_DATI, cartella_output: str | Path = DIR_MODELLI) -> dict:
    cartella_dati = Path(cartella_dati)
    cartella_output = Path(cartella_output)
    cartella_output.mkdir(parents=True, exist_ok=True)

    donazione = pd.read_csv(cartella_dati / "donazione.csv")
    donazione_riga = pd.read_csv(cartella_dati / "donazione_riga.csv")
    turno = pd.read_csv(cartella_dati / "turno.csv")

    df_arrivi = costruisci_variabili_arrivi(donazione, donazione_riga)
    modello_arrivi = costruisci_pipeline_arrivi()
    modello_arrivi.fit(df_arrivi[VARIABILI_ARRIVI], df_arrivi["donati"])

    validi_media4 = df_arrivi[df_arrivi["media4"] > 0]
    rapporti = validi_media4["donati"] / validi_media4["media4"]
    q10 = float(rapporti.quantile(0.10))
    q90 = float(rapporti.quantile(0.90))

    artefatto_arrivi = {
        "modello": modello_arrivi,
        "variabili": VARIABILI_ARRIVI,
        "q10": q10,
        "q90": q90,
        "punti_noti": sorted(donazione["punto_id"].dropna().unique().tolist()),
    }
    path_arrivi = cartella_output / "modello_arrivi.joblib"
    joblib.dump(artefatto_arrivi, path_arrivi)

    df_turni = costruisci_variabili_turni(turno)
    ricerca = GridSearchCV(
        costruisci_pipeline_turni(),
        {"m__C": [0.1, 1, 10]},
        cv=TimeSeriesSplit(n_splits=3),
        scoring="average_precision",
        n_jobs=-1,
    )
    ricerca.fit(df_turni[VARIABILI_TURNI], df_turni["assenza"])
    modello_turni = ricerca.best_estimator_

    prob_train = modello_turni.predict_proba(df_turni[VARIABILI_TURNI])[:, 1]
    artefatto_turni = {
        "modello": modello_turni,
        "variabili": VARIABILI_TURNI,
        "best_C": ricerca.best_params_["m__C"],
        "soglia_medio": 0.25,
        "soglia_alto": 0.35,   # regola del termometro decisa sul backtest (W4-08), uguale alla tabella parametro
        "prob_media_storica": float(np.mean(prob_train)),
    }
    path_turni = cartella_output / "modello_turni.joblib"
    joblib.dump(artefatto_turni, path_turni)

    print(f"Salvato {path_arrivi} (righe train={len(df_arrivi)}, q10={q10:.3f}, q90={q90:.3f})")
    print(f"Salvato {path_turni} (righe train={len(df_turni)}, best C={ricerca.best_params_['m__C']})")
    return {"arrivi": path_arrivi, "turni": path_turni}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Addestra e salva i modelli arrivi e turni in .joblib")
    parser.add_argument("--dati", type=str, default=str(DEFAULT_DATI), help="Cartella dei CSV")
    parser.add_argument("--out", type=str, default=str(DIR_MODELLI), help="Cartella output .joblib")
    args = parser.parse_args()
    addestra_tutto(args.dati, args.out)