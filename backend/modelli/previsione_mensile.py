"""Previsione mensile di rete: kg donati e kg scartati del mese, per punto e in totale.

Origine: notebook W4_previsione_arrivi_4anni, sezione 6 ("stesso mese dell'anno prima x andamento").
Non e' un modello addestrato: e' un calcolo, quindi nessun file .joblib.

Metodo (solo mesi gia' chiusi):
    kg al giorno dello stesso mese dell'anno prima
    x (media kg al giorno degli ultimi 3 mesi / media kg al giorno degli stessi 3 mesi dell'anno prima)
    x giorni del mese da prevedere
Il totale di rete e' la somma delle previsioni dei punti.

Backtest nov 2024 - ott 2026 (WAPE, piu' bassa = meglio):
    kg donati:   per punto 29,6% | totale di rete 14,8%
    kg scartati: per punto 56,5% | totale di rete 28,7%
Da mostrare solo il **totale di rete**: per punto e' troppo incerto (soprattutto per gli scarti).

Come lo usa il backend
----------------------
A inizio mese, con gli eventi gia' nel database:
    righe = prevedi_mese(eventi, "2026-11")
dove `eventi` ha le colonne data, punto_id, kg:
    donati:   SELECT d.data, d.punto_id, r.kg FROM solidale.donazione_riga r
              JOIN solidale.donazione d ON d.id = r.donazione_id;
    scartati: SELECT data, punto_id, kg FROM solidale.scarto;
Il risultato ha una riga per punto piu' una riga "TOTALE" (punto_id = None).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

MODELLO = "stagione_x_andamento"
VERSIONE = "1.0"


def kg_mensili(eventi: pd.DataFrame) -> pd.DataFrame:
    """Tabella mese x punto con i kg totali; i mesi senza eventi valgono 0."""
    df = eventi.copy()
    df["data"] = pd.to_datetime(df["data"])
    mese = df.groupby(["punto_id", df["data"].dt.to_period("M")])["kg"].sum().unstack(0).fillna(0.0)
    completo = pd.period_range(mese.index.min(), mese.index.max(), freq="M")
    return mese.reindex(completo, fill_value=0.0)


def previsioni_tutti_i_mesi(mese: pd.DataFrame) -> pd.DataFrame:
    """Previsione di ogni mese usando solo i mesi precedenti (stessa formula del notebook)."""
    giorni = pd.Series([p.days_in_month for p in mese.index], index=mese.index)
    al_giorno = mese.div(giorni, axis=0)
    ultimi3 = al_giorno.shift(1).rolling(3).mean()
    andamento = (ultimi3 / ultimi3.shift(12)).replace([np.inf, -np.inf], np.nan)
    return (al_giorno.shift(12) * andamento).mul(giorni, axis=0)


def prevedi_mese(eventi: pd.DataFrame, mese_da_prevedere: str) -> pd.DataFrame:
    """kg previsti nel mese indicato (AAAA-MM), per punto e totale di rete.

    Servono almeno 15 mesi chiusi prima del mese da prevedere (stesso mese dell'anno prima
    e i 3 mesi che lo precedono). I mesi dal mese da prevedere in poi vengono ignorati.
    """
    target = pd.Period(mese_da_prevedere, freq="M")
    mese = kg_mensili(eventi)
    mese = mese[mese.index < target]
    if len(mese) < 15:
        raise ValueError("Servono almeno 15 mesi di storico chiusi prima del mese da prevedere")
    # aggiungo il mese da prevedere (vuoto) per far scorrere la formula fino a lui
    mese = mese.reindex(pd.period_range(mese.index.min(), target, freq="M"), fill_value=0.0)
    prev = previsioni_tutti_i_mesi(mese).loc[target]
    out = pd.DataFrame({"punto_id": prev.index, "kg_previsti": prev.values.round(1)})
    out = pd.concat([out, pd.DataFrame([{"punto_id": None, "kg_previsti": round(float(prev.sum()), 1)}])],
                    ignore_index=True)
    out["mese"] = str(target)
    out["periodo_inizio"] = target.start_time.date()
    out["periodo_fine"] = target.end_time.date()
    out["modello"], out["versione"] = MODELLO, VERSIONE
    return out[["mese", "punto_id", "kg_previsti", "periodo_inizio", "periodo_fine", "modello", "versione"]]


def wape(reale, prev) -> float:
    reale, prev = np.asarray(reale, float), np.asarray(prev, float)
    return float(np.abs(reale - prev).sum() / reale.sum())


def backtest(eventi: pd.DataFrame, da: str = "2024-11", a: str = "2026-10", primo_mese: str = "2022-11") -> dict:
    """WAPE per punto e di rete sui mesi da `da` ad `a` (come nel notebook)."""
    mese = kg_mensili(eventi).loc[primo_mese:a]
    prev = previsioni_tutti_i_mesi(mese).loc[da:]
    reale = mese.loc[da:]
    return {"per_punto": wape(reale.values.ravel(), prev.values.ravel()),
            "totale_rete": wape(reale.sum(axis=1), prev.sum(axis=1))}
