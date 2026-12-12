import numpy as np
import pandas as pd
import holidays

FESTIVI_TO = holidays.Italy(years=list(range(2022, 2031)), subdiv="TO")

VARIABILI_ARRIVI = [
    "punto_id",
    "lag1",
    "lag2",
    "media4",
    "media8",
    "livello_punto",
    "quota_ferie",
    "festivi",
    "pre_natale",
    "stagione_anno_scorso",
    "stima_stagionale",
]

CATEGORICHE_TURNI = ["punto_id", "fascia_tipo", "giorno"]
VARIABILI_TURNI = CATEGORICHE_TURNI + [
    "ferie",
    "n_assegnati",
    "rischio_squadra",
    "tasso_punto",
    "tasso_stagione",
]


def _calendario_settimana(lunedi: pd.Timestamp) -> dict:
    giorni = pd.date_range(lunedi, periods=6)
    mg = giorni.month * 100 + giorni.day
    return {
        "settimana": lunedi,
        "quota_ferie": float(((mg >= 1215) | (mg <= 110) | ((mg >= 701) & (mg <= 831))).mean()),
        "festivi": int(sum(g.date() in FESTIVI_TO for g in giorni)),
        "pre_natale": float(((giorni.month == 12) & (giorni.day <= 24)).mean()),
    }


def costruisci_variabili_arrivi(
    donazione: pd.DataFrame,
    donazione_riga: pd.DataFrame,
    settimana_target: str | pd.Timestamp | None = None,
    punti: list[str] | None = None,
) -> pd.DataFrame:
    don = donazione.copy()
    don["data"] = pd.to_datetime(don["data"])
    righe = donazione_riga.merge(don, left_on="donazione_id", right_on="id", how="left")
    righe["settimana"] = righe["data"].dt.to_period("W").dt.start_time

    punti_lista = sorted(punti) if punti is not None else sorted(don["punto_id"].dropna().unique())
    sett_min = righe["settimana"].min()
    if sett_min == pd.Timestamp("2022-10-31"):
        sett_min = pd.Timestamp("2022-11-07")

    sett_max = righe["settimana"].max()
    if settimana_target is not None:
        target_ts = pd.to_datetime(settimana_target).to_period("W").start_time
        if target_ts > sett_max:
            sett_max = target_ts
    else:
        target_ts = None

    settimane = pd.date_range(sett_min, sett_max, freq="W-MON")
    tab = pd.MultiIndex.from_product([punti_lista, settimane], names=["punto_id", "settimana"]).to_frame(index=False)

    agg_kg = righe.groupby(["punto_id", "settimana"])["kg"].sum().rename("donati")
    tab = tab.join(agg_kg, on=["punto_id", "settimana"])

    if target_ts is not None:
        mask_passato = tab["settimana"] < target_ts
        tab.loc[mask_passato, "donati"] = tab.loc[mask_passato, "donati"].fillna(0.0)
    else:
        tab["donati"] = tab["donati"].fillna(0.0)

    cal_df = pd.DataFrame([_calendario_settimana(s) for s in settimane])
    tab = tab.merge(cal_df, on="settimana", how="left")

    if target_ts is not None:
        t = tab.sort_values(["punto_id", "settimana"]).copy()
        g = t.groupby("punto_id")["donati"]
        t["lag1"] = g.shift(1)
        t["lag2"] = g.shift(2)
        t["media4"] = g.transform(lambda x: x.shift(1).rolling(4, min_periods=1).mean())
        t["media8"] = g.transform(lambda x: x.shift(1).rolling(8, min_periods=1).mean())
        t["livello_punto"] = g.transform(lambda x: x.shift(1).expanding().mean())
        t["stagione_anno_scorso"] = g.transform(lambda x: x.shift(50).rolling(5, min_periods=1).mean())
        media8_anno_scorso = g.transform(lambda x: x.shift(53).rolling(8, min_periods=1).mean())
        crescita = (t["media8"] / media8_anno_scorso).replace([np.inf, -np.inf], np.nan)
        t["stima_stagionale"] = (t["stagione_anno_scorso"] * crescita).fillna(t["media4"])
        return t[t["settimana"] == target_ts].reset_index(drop=True)

    t_strict = tab.sort_values(["punto_id", "settimana"]).copy()
    g_s = t_strict.groupby("punto_id")["donati"]
    t_strict["lag1"] = g_s.shift(1)
    t_strict["lag2"] = g_s.shift(2)
    t_strict["media4"] = g_s.transform(lambda x: x.shift(1).rolling(4).mean())
    t_strict["media8"] = g_s.transform(lambda x: x.shift(1).rolling(8).mean())
    t_strict["livello_punto"] = g_s.transform(lambda x: x.shift(1).expanding().mean())
    t_strict["stagione_anno_scorso"] = g_s.transform(lambda x: x.shift(50).rolling(5).mean())
    m8_prev = g_s.transform(lambda x: x.shift(53).rolling(8).mean())
    cresc = (t_strict["media8"] / m8_prev).replace([np.inf, -np.inf], np.nan)
    t_strict["stima_stagionale"] = (t_strict["stagione_anno_scorso"] * cresc).fillna(t_strict["media4"])
    return t_strict.dropna(subset=["media8", "stagione_anno_scorso"]).reset_index(drop=True)


def _storico_settimanale(df: pd.DataFrame, chiavi: list[str], colonna: str) -> pd.DataFrame:
    sett = df.groupby(chiavi + ["settimana"])[colonna].agg(["sum", "count"]).reset_index()
    sett = sett.sort_values("settimana")
    g = sett.groupby(chiavi)
    sett["somma_prec"] = g["sum"].cumsum() - sett["sum"]
    sett["conta_prec"] = g["count"].cumsum() - sett["count"]
    return sett[chiavi + ["settimana", "somma_prec", "conta_prec"]]


def costruisci_variabili_turni(
    assegnazioni_storiche: pd.DataFrame,
    assegnazioni_future: pd.DataFrame | None = None,
) -> pd.DataFrame:
    stor = assegnazioni_storiche.copy()
    stor["data"] = pd.to_datetime(stor["data"])
    stor["scoperto"] = (stor["stato"] == "scoperto").astype(int)
    stor["_is_future"] = 0

    if assegnazioni_future is not None and len(assegnazioni_future) > 0:
        fut = assegnazioni_future.copy()
        fut["data"] = pd.to_datetime(fut["data"])
        fut["scoperto"] = 0
        fut["_is_future"] = 1
        df_all = pd.concat([stor, fut], ignore_index=True)
    else:
        df_all = stor

    df_all["fascia_tipo"] = df_all["fascia"].astype(str).str.split().str[0].str.capitalize()
    df_all["settimana"] = df_all["data"].dt.to_period("W").dt.start_time

    turni = (
        df_all.groupby(["punto_id", "data", "fascia_tipo", "settimana"], as_index=False)
        .agg(
            n_assegnati=("volontario_id", "size"),
            n_scoperti=("scoperto", "sum"),
            _is_future=("_is_future", "max"),
        )
    )
    turni["assenza"] = (turni["n_scoperti"] > 0).astype(int)
    turni = turni.sort_values(["data", "fascia_tipo", "punto_id"]).reset_index(drop=True)

    stor_only = df_all[df_all["_is_future"] == 0]
    turni_stor = turni[turni["_is_future"] == 0]

    glob = stor_only.groupby("settimana")["scoperto"].agg(["sum", "count"]).sort_index()
    glob_sum_prec = glob["sum"].cumsum() - glob["sum"]
    glob_cnt_prec = glob["count"].cumsum() - glob["count"]
    media_ass_series = (glob_sum_prec / glob_cnt_prec.where(glob_cnt_prec > 0)).rename("media_ass")
    fallback_ass_globale = float(stor_only["scoperto"].mean()) if len(stor_only) > 0 else 0.10

    glob_t = turni_stor.groupby("settimana")["assenza"].agg(["sum", "count"]).sort_index()
    glob_t_sum_prec = glob_t["sum"].cumsum() - glob_t["sum"]
    glob_t_cnt_prec = glob_t["count"].cumsum() - glob_t["count"]
    media_turni_series = (glob_t_sum_prec / glob_t_cnt_prec.where(glob_t_cnt_prec > 0)).rename("media_turni")
    fallback_turni_globale = float(turni_stor["assenza"].mean()) if len(turni_stor) > 0 else 0.29

    vol_sett = _storico_settimanale(stor_only, ["volontario_id"], "scoperto")
    vol_tot = (
        stor_only.groupby("volontario_id")["scoperto"]
        .agg(tot_sum="sum", tot_cnt="count")
        .reset_index()
    )

    a = df_all.merge(vol_sett, on=["volontario_id", "settimana"], how="left")
    a = a.merge(vol_tot, on="volontario_id", how="left")
    a = a.join(media_ass_series, on="settimana")
    a["media_ass"] = a["media_ass"].fillna(fallback_ass_globale)

    use_tot = a["somma_prec"].isna() & (a["_is_future"] == 1)
    somma_v = np.where(use_tot, a["tot_sum"].fillna(0), a["somma_prec"].fillna(0))
    conta_v = np.where(use_tot, a["tot_cnt"].fillna(0), a["conta_prec"].fillna(0))
    a["tasso_vol"] = np.where(conta_v > 0, somma_v / np.where(conta_v > 0, conta_v, 1), a["media_ass"])

    squadra = a.groupby(["punto_id", "data", "fascia_tipo"])["tasso_vol"].mean().rename("rischio_squadra")
    turni = turni.join(squadra, on=["punto_id", "data", "fascia_tipo"])

    punto_sett = _storico_settimanale(turni_stor, ["punto_id"], "assenza")
    punto_tot = (
        turni_stor.groupby("punto_id")["assenza"]
        .agg(tot_sum="sum", tot_cnt="count")
        .reset_index()
    )
    turni = turni.merge(punto_sett, on=["punto_id", "settimana"], how="left")
    turni = turni.merge(punto_tot, on="punto_id", how="left")
    turni = turni.join(media_turni_series, on="settimana")
    turni["media_turni"] = turni["media_turni"].fillna(fallback_turni_globale)

    use_tot_p = turni["somma_prec"].isna() & (turni["_is_future"] == 1)
    somma_p = np.where(use_tot_p, turni["tot_sum"].fillna(0), turni["somma_prec"].fillna(0))
    conta_p = np.where(use_tot_p, turni["tot_cnt"].fillna(0), turni["conta_prec"].fillna(0))
    turni["tasso_punto"] = np.where(
        conta_p > 0,
        somma_p / np.where(conta_p > 0, conta_p, 1),
        turni["media_turni"],
    )
    turni = turni.drop(columns=["somma_prec", "conta_prec", "tot_sum", "tot_cnt", "media_turni"])

    turni["anno"] = turni["data"].dt.year
    turni["mese_n"] = turni["data"].dt.month
    per_anno_mese = (
        turni_stor.groupby([turni_stor["data"].dt.year.rename("anno"), turni_stor["data"].dt.month.rename("mese_n")])["assenza"]
        .agg(["sum", "count"])
        .reset_index()
    )

    coppie_am = turni[["anno", "mese_n"]].drop_duplicates()
    stagione_rows = []
    for _, r in coppie_am.iterrows():
        prec = per_anno_mese[(per_anno_mese["mese_n"] == r["mese_n"]) & (per_anno_mese["anno"] < r["anno"])]
        val = float(prec["sum"].sum() / prec["count"].sum()) if prec["count"].sum() > 0 else np.nan
        stagione_rows.append({"anno": r["anno"], "mese_n": r["mese_n"], "tasso_stagione": val})
    turni = turni.merge(pd.DataFrame(stagione_rows), on=["anno", "mese_n"], how="left")

    turni["giorno"] = turni["data"].dt.day_name()
    md = turni["data"].dt.month * 100 + turni["data"].dt.day
    turni["ferie"] = (((md >= 1215) | (md <= 110)) | ((md >= 701) & (md <= 831))).astype(int)

    if assegnazioni_future is not None and len(assegnazioni_future) > 0:
        fut_turni = turni[turni["_is_future"] == 1].copy()
        fut_turni["tasso_stagione"] = fut_turni["tasso_stagione"].fillna(fallback_turni_globale)
        return fut_turni.drop(columns=["_is_future"]).reset_index(drop=True)

    prima_sett = turni["settimana"] == turni["settimana"].min()
    turni = turni[~prima_sett].dropna(subset=["tasso_stagione"]).drop(columns=["_is_future"]).reset_index(drop=True)
    return turni