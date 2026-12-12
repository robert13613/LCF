from pathlib import Path
import joblib
import numpy as np
import pandas as pd

from modelli.features import (
    VARIABILI_ARRIVI,
    VARIABILI_TURNI,
    costruisci_variabili_arrivi,
    costruisci_variabili_turni,
)

DIR_MODELLI = Path(__file__).resolve().parent


def _livello_rischio(prob: float, soglia_medio: float = 0.25, soglia_alto: float = 0.40) -> str:
    if prob >= soglia_alto:
        return "alto"
    if prob >= soglia_medio:
        return "medio"
    return "basso"


def prevedi_arrivi(
    donazione: pd.DataFrame,
    donazione_riga: pd.DataFrame,
    settimana_target: str | pd.Timestamp | None = None,
    punti: list[str] | None = None,
    path_modello: str | Path = DIR_MODELLI / "modello_arrivi.joblib",
) -> pd.DataFrame:
    artefatto = joblib.load(path_modello)
    modello = artefatto["modello"]
    q10 = artefatto["q10"]
    q90 = artefatto["q90"]
    punti_noti = set(artefatto.get("punti_noti", []))

    if settimana_target is None:
        ultima_data = pd.to_datetime(donazione["data"]).max()
        settimana_target = ultima_data.to_period("W").start_time + pd.Timedelta(weeks=1)

    feat = costruisci_variabili_arrivi(
        donazione=donazione,
        donazione_riga=donazione_riga,
        settimana_target=settimana_target,
        punti=punti,
    )

    pred_raw = np.clip(modello.predict(feat[VARIABILI_ARRIVI]), 0.0, None)
    is_nuovo = ~feat["punto_id"].isin(punti_noti)
    kg_previsti = np.where(is_nuovo, feat["media4"].fillna(0.0), pred_raw)

    base_int = feat["media4"].where(feat["media4"] > 0, kg_previsti)
    intervallo_basso = np.clip(base_int * q10, 0.0, None)
    intervallo_alto = np.clip(base_int * q90, intervallo_basso, None)

    return pd.DataFrame({
        "punto_id": feat["punto_id"],
        "settimana": feat["settimana"].dt.strftime("%Y-%m-%d"),
        "kg_previsti": np.round(kg_previsti, 1),
        "intervallo_basso": np.round(intervallo_basso, 1),
        "intervallo_alto": np.round(intervallo_alto, 1),
    })


def rischio_turni(
    assegnazioni_storiche: pd.DataFrame,
    assegnazioni_da_prevedere: pd.DataFrame,
    path_modello: str | Path = DIR_MODELLI / "modello_turni.joblib",
) -> dict[str, pd.DataFrame]:
    artefatto = joblib.load(path_modello)
    modello = artefatto["modello"]
    s_medio = artefatto.get("soglia_medio", 0.25)
    s_alto = artefatto.get("soglia_alto", 0.40)

    feat = costruisci_variabili_turni(
        assegnazioni_storiche=assegnazioni_storiche,
        assegnazioni_future=assegnazioni_da_prevedere,
    )

    prob = modello.predict_proba(feat[VARIABILI_TURNI])[:, 1]
    turni_out = pd.DataFrame({
        "punto_id": feat["punto_id"],
        "data": feat["data"].dt.strftime("%Y-%m-%d"),
        "fascia": feat["fascia_tipo"],
        "n_assegnati": feat["n_assegnati"],
        "probabilita": np.round(prob, 3),
        "livello": [_livello_rischio(p, s_medio, s_alto) for p in prob],
    })

    punti_out = (
        turni_out.groupby("punto_id", as_index=False)
        .agg(
            turni_totali=("probabilita", "size"),
            turni_alto_rischio=("livello", lambda s: int((s == "alto").sum())),
            probabilita_media=("probabilita", "mean"),
            probabilita_massima=("probabilita", "max"),
        )
    )
    punti_out["probabilita_media"] = punti_out["probabilita_media"].round(3)
    punti_out["probabilita_massima"] = punti_out["probabilita_massima"].round(3)
    punti_out["livello_punto"] = [
        _livello_rischio(p, s_medio, s_alto) for p in punti_out["probabilita_media"]
    ]

    return {"turni": turni_out, "punti": punti_out}