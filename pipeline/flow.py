import os
import re
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from prefect import flow, task, get_run_logger

try:
    from regole import (
        data,
        CATEGORIE_CANONICHE,
        CAT_TO_ID,
        CAT_TO_PESO_PZ,
        MAPPA_CATEGORIE,
        MAPPA_PUNTI,
        MAPPA_CAUSALI_SCARTO,
        MAPPA_STATI_TURNO,
    )
except ImportError:
    from pipeline.regole import (
        data,
        CATEGORIE_CANONICHE,
        CAT_TO_ID,
        CAT_TO_PESO_PZ,
        MAPPA_CATEGORIE,
        MAPPA_PUNTI,
        MAPPA_CAUSALI_SCARTO,
        MAPPA_STATI_TURNO,
    )


METADATI_CATEGORIE = {
    1:  ("alimentare",      True,  False, True),
    2:  ("alimentare",      True,  True,  True),
    3:  ("alimentare",      True,  True,  True),
    4:  ("alimentare",      True,  False, True),
    5:  ("alimentare",      True,  False, True),
    6:  ("alimentare",      False, False, True),
    7:  ("alimentare",      False, False, True),
    8:  ("alimentare",      False, False, True),
    9:  ("alimentare",      False, False, True),
    10: ("alimentare",      False, False, True),
    11: ("prima_necessita", False, False, False),
    12: ("alimentare",      False, False, True),
    13: ("alimentare",      False, False, True),
    14: ("prima_necessita", False, False, False),
}

GIORNI_ISO = {
    "Lun": 1, "Mar": 2, "Mer": 3, "Gio": 4, "Ven": 5, "Sab": 6, "Dom": 7
}


def separa_quantita(valore_str):
    s = str(valore_str).strip().lower().replace(",", ".")
    match_num = re.search(r"(\d+(?:\.\d+)?)", s)
    match_unit = re.search(r"(kg|pz|pezzi|n\.?)", s)
    if not match_num or not match_unit:
        raise ValueError(f"Quantità illeggibile: {valore_str}")
    numero = round(float(match_num.group(1)), 2)
    unita = "kg" if match_unit.group(1) == "kg" else "pz"
    return pd.Series([numero, unita])


def get_db_engine():
    load_dotenv()
    db_url = os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")
    if not db_url:
        host = os.getenv("DB_HOST")
        port = os.getenv("DB_PORT", "5432")
        name = os.getenv("DB_NAME", "postgres")
        user = os.getenv("DB_USER")
        pwd = os.getenv("DB_PASSWORD")
        if all([host, user, pwd]):
            db_url = f"postgresql+psycopg2://{user}:{pwd}@{host}:{port}/{name}"
    if not db_url:
        raise RuntimeError("Variabile DATABASE_URL non trovata nel file .env")
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql+psycopg2://", 1)
    elif db_url.startswith("postgresql://") and "+psycopg2" not in db_url:
        db_url = db_url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return create_engine(db_url)


@task(name="Estrai dati")
def estrai():
    logger = get_run_logger()
    logger.info("Fase 1: ESTRAI - lettura dei file Excel sorgente")
    return {
        "punti_raw": pd.read_excel("anagrafiche_buby_solidale.xlsx", sheet_name="Punti di ritiro"),
        "beneficiari_raw": pd.read_excel("anagrafiche_buby_solidale.xlsx", sheet_name="Beneficiari anonimi"),
        "donazioni_raw": pd.read_excel("donazioni_set2025_ott2026.xlsx", sheet_name="Donazioni"),
        "giacenze_raw": pd.read_excel("magazzino_giacenze_scarti.xlsx", sheet_name="Giacenze"),
        "scarti_raw": pd.read_excel("magazzino_giacenze_scarti.xlsx", sheet_name="Scarti"),
        "turni_raw": pd.read_excel("turni_volontari.xlsx", sheet_name="Turni"),
    }


@task(name="Pulisci dati")
def pulisci(dati):
    logger = get_run_logger()
    logger.info("Fase 2: PULISCI - normalizzazione e allineamento allo schema solidale")

    # 1. punto_ritiro & punto_apertura
    df_p = dati["punti_raw"].copy()
    df_p["id"] = df_p["id_punto"].astype(str).str.strip()
    df_p["nome"] = df_p["nome"].astype(str).str.strip()
    df_p["comune"] = df_p["comune"].astype(str).str.strip()
    df_p["indirizzo"] = df_p["indirizzo"].astype(str).str.strip()
    df_p["frigorifero"] = df_p["frigorifero"].astype(str).str.strip().str.lower().map({"si": True, "sì": True, "no": False})
    punto_ritiro = df_p[["id", "nome", "comune", "indirizzo", "capienza_kg", "frigorifero"]].copy()

    righe_apertura = []
    for _, r in df_p.iterrows():
        giorni = [g.strip() for g in str(r["giorni_apertura"]).split("/")]
        fasce = [f.strip() for f in str(r["orario"]).split("/")]
        for g in giorni:
            g_iso = GIORNI_ISO[g]
            for f in fasce:
                ini, fin = [x.strip() for x in f.split("-")]
                righe_apertura.append({
                    "punto_id": r["id"],
                    "giorno_settimana": g_iso,
                    "ora_apertura": ini,
                    "ora_chiusura": fin,
                })
    punto_apertura = pd.DataFrame(righe_apertura)

    # 2. categoria_prodotto (14 canoniche)
    righe_cat = []
    for cid, nome, unita_std, peso_pz in CATEGORIE_CANONICHE:
        macro, deperibile, richiede_frigo, conta_pasti = METADATI_CATEGORIE[cid]
        righe_cat.append({
            "nome": nome,
            "macro": macro,
            "unita_standard": unita_std,
            "peso_medio_pz_kg": peso_pz,
            "deperibile": deperibile,
            "richiede_frigo": richiede_frigo,
            "conta_come_pasti": conta_pasti,
        })
    categoria_prodotto = pd.DataFrame(righe_cat)

    # 3. beneficiario
    df_b = dati["beneficiari_raw"].copy()
    df_b["id"] = df_b["id_beneficiario"].astype(str).str.strip()
    df_b = df_b.drop_duplicates(subset=["id"]).copy()
    df_b["n_componenti"] = df_b["n_componenti"].astype(int)
    df_b["n_minori"] = df_b["n_minori"].fillna(0).astype(int)
    df_b["n_over65"] = df_b["n_over65"].fillna(0).astype(int)
    mask_viol = (df_b["n_minori"] + df_b["n_over65"]) > df_b["n_componenti"]
    df_b.loc[mask_viol, "n_minori"] = df_b.loc[mask_viol, "n_componenti"] - df_b.loc[mask_viol, "n_over65"]
    df_b["punto_riferimento_id"] = df_b["punto_ritiro_riferimento"].astype(str).str.strip().map(MAPPA_PUNTI)
    df_b["data_prima_registrazione"] = df_b["data_prima_registrazione"].apply(data)
    df_b["accessi_ultimi_12_mesi"] = df_b["accessi_ultimi_12_mesi"].astype(int)
    df_b["accessi_riferiti_al"] = "2026-10-31"
    df_b["stato_scheda"] = df_b["stato_scheda"].astype(str).str.strip().str.lower()
    beneficiario = df_b[
        [
            "id", "fascia_eta_referente", "n_componenti", "n_minori", "n_over65",
            "comune_residenza", "punto_riferimento_id", "data_prima_registrazione",
            "accessi_ultimi_12_mesi", "accessi_riferiti_al", "stato_scheda",
        ]
    ].copy()

    # 4. donazione & donazione_riga & stato_donazione
    df_d = dati["donazioni_raw"].copy()
    df_d["id_donazione"] = df_d["id_donazione"].astype(str).str.strip()
    df_d["data"] = df_d["data"].apply(data)
    df_d["punto_id"] = df_d["punto_ritiro"].astype(str).str.strip().map(MAPPA_PUNTI)
    df_d["prodotto_originale"] = df_d["prodotto"].astype(str).str.strip()
    df_d["donatore_id"] = df_d["codice_donatore"].apply(
        lambda x: None if pd.isna(x) or str(x).strip() == "" else str(x).strip()
    )
    df_d[["quantita", "unita"]] = df_d["quantita"].apply(separa_quantita)
    df_d["categoria"] = df_d["prodotto_originale"].map(MAPPA_CATEGORIE)
    df_d["categoria_id"] = df_d["categoria"].map(CAT_TO_ID)
    df_d["kg_stimato"] = df_d["unita"] == "pz"
    df_d["kg"] = df_d.apply(
        lambda r: r["quantita"] if r["unita"] == "kg" else round(r["quantita"] * CAT_TO_PESO_PZ[r["categoria"]], 2),
        axis=1,
    )
    df_d = df_d.drop_duplicates(
        subset=["id_donazione", "data", "punto_id", "prodotto_originale", "quantita", "unita"]
    ).copy()

    mappa_don = df_d.dropna(subset=["donatore_id"]).groupby("id_donazione")["donatore_id"].first()
    df_d["donatore_id_testata"] = df_d["id_donazione"].map(mappa_don)

    donazione = (
        df_d.groupby("id_donazione", as_index=False)
        .agg(data=("data", "first"), donatore_id=("donatore_id_testata", "first"), punto_id=("punto_id", "first"))
        .rename(columns={"id_donazione": "id"})
    )
    donazione["canale"] = "storico"
    donazione["messaggio_id"] = None
    donazione["stato_corrente"] = "ricevuta"
    donazione = donazione[["id", "data", "donatore_id", "punto_id", "canale", "messaggio_id", "stato_corrente"]]

    donazione_riga = df_d[
        ["id_donazione", "categoria_id", "prodotto_originale", "quantita", "unita", "kg", "kg_stimato"]
    ].rename(columns={"id_donazione": "donazione_id"}).copy()

    stato_donazione = pd.DataFrame({
        "donazione_id": donazione["id"],
        "stato": "ricevuta",
        "cambiato_il": pd.to_datetime(donazione["data"]),
        "utente_id": None,
        "nota": "Caricamento storico iniziale",
    })

    # 5. giacenza (aggregata per PK: data_rilevazione, punto_id, categoria_id)
    df_g = dati["giacenze_raw"].copy()
    df_g["data_rilevazione"] = df_g["data_rilevazione"].apply(data)
    df_g["punto_id"] = df_g["id_punto"].astype(str).str.strip().map(MAPPA_PUNTI)
    df_g["categoria"] = df_g["prodotto"].astype(str).str.strip().map(MAPPA_CATEGORIE)
    df_g["categoria_id"] = df_g["categoria"].map(CAT_TO_ID)
    df_g[["quantita", "unita"]] = df_g["quantita"].apply(separa_quantita)
    df_g["kg"] = df_g.apply(
        lambda r: r["quantita"] if r["unita"] == "kg" else round(r["quantita"] * CAT_TO_PESO_PZ[r["categoria"]], 2),
        axis=1,
    )
    df_g["scadenza_piu_vicina"] = df_g["scadenza_piu_vicina"].apply(lambda x: data(x, allow_null=True))

    giacenza = (
        df_g.groupby(["data_rilevazione", "punto_id", "categoria_id"], as_index=False)
        .agg(
            quantita=("quantita", "sum"),
            unita=("unita", "first"),
            kg=("kg", "sum"),
            scadenza_piu_vicina=("scadenza_piu_vicina", "min"),
        )
    )
    giacenza["quantita"] = giacenza["quantita"].round(2)
    giacenza["kg"] = giacenza["kg"].round(2)

    # 6. scarto
    df_s = dati["scarti_raw"].copy()
    df_s["data"] = df_s["data"].apply(data)
    df_s["punto_id"] = df_s["punto"].astype(str).str.strip().map(MAPPA_PUNTI)
    df_s["prodotto_originale"] = df_s["prodotto"].astype(str).str.strip()
    df_s["categoria"] = df_s["prodotto_originale"].map(MAPPA_CATEGORIE)
    df_s["categoria_id"] = df_s["categoria"].map(CAT_TO_ID)
    df_s[["quantita", "unita"]] = df_s["quantita"].apply(separa_quantita)
    df_s["kg"] = df_s.apply(
        lambda r: r["quantita"] if r["unita"] == "kg" else round(r["quantita"] * CAT_TO_PESO_PZ[r["categoria"]], 2),
        axis=1,
    )
    df_s["causale_originale"] = df_s["causale"].astype(str).str.strip()
    df_s["causale"] = df_s["causale_originale"].map(MAPPA_CAUSALI_SCARTO)
    df_s["operatore_id"] = df_s["operatore"].astype(str).str.strip()
    scarto = df_s[
        [
            "data", "punto_id", "categoria_id", "prodotto_originale",
            "quantita", "unita", "kg", "causale", "causale_originale", "operatore_id",
        ]
    ].copy()

    # 7. turno (slot univoci) & assegnazione (righe volontario)
    df_t = dati["turni_raw"].copy()
    df_t["id"] = df_t["id_turno"].astype(str).str.strip()
    df_t["punto_id"] = df_t["id_punto"].astype(str).str.strip().map(MAPPA_PUNTI)
    df_t["data"] = df_t["data"].apply(data)
    fascia_raw = df_t["fascia"].astype(str).str.strip()
    df_t["fascia"] = fascia_raw.apply(lambda x: "mattina" if x.lower().startswith("mattina") else "pomeriggio")
    df_t["ora_inizio"] = fascia_raw.apply(lambda x: "08:30" if x.lower().startswith("mattina") else "14:30")
    df_t["ora_fine"] = fascia_raw.apply(lambda x: "12:30" if x.lower().startswith("mattina") else "18:30")
    df_t["volontario_id"] = df_t["id_volontario"].astype(str).str.strip()
    df_t["ore_pianificate"] = df_t["ore_pianificate"].astype(float)
    df_t["stato"] = df_t["stato"].astype(str).str.strip().map(MAPPA_STATI_TURNO)
    df_t["sostituto_id"] = df_t["id_sostituto"].apply(
        lambda x: None if pd.isna(x) or str(x).strip() == "" else str(x).strip()
    )

    turno = (
        df_t[["punto_id", "data", "fascia", "ora_inizio", "ora_fine"]]
        .drop_duplicates(subset=["punto_id", "data", "fascia"])
        .sort_values(["data", "punto_id", "fascia"])
        .reset_index(drop=True)
    )

    # 8. Anagrafiche derivate (donatore, volontario, operatore)
    codici_don = sorted(donazione["donatore_id"].dropna().unique())
    donatore = pd.DataFrame({"id": codici_don, "tipo": None, "tipo_sintetico": False})

    codici_vol = sorted(set(df_t["volontario_id"].dropna()).union(set(df_t["sostituto_id"].dropna())))
    volontario = pd.DataFrame({"id": codici_vol, "punto_preferito_id": None, "attivo": True})

    codici_op = sorted(scarto["operatore_id"].dropna().unique())
    operatore = pd.DataFrame({"id": codici_op, "ruolo": None})

    return {
        "punto_ritiro": punto_ritiro,
        "punto_apertura": punto_apertura,
        "categoria_prodotto": categoria_prodotto,
        "donatore": donatore,
        "volontario": volontario,
        "operatore": operatore,
        "beneficiario": beneficiario,
        "donazione": donazione,
        "donazione_riga": donazione_riga,
        "stato_donazione": stato_donazione,
        "giacenza": giacenza,
        "scarto": scarto,
        "turno": turno,
        "assegnazione_raw": df_t,
    }


@task(name="Valida dati")
def valida(dati):
    logger = get_run_logger()
    logger.info("Fase 3: VALIDA - verifica vincoli prima del caricamento")

    assert len(dati["punto_ritiro"]) == 7
    assert len(dati["categoria_prodotto"]) == 14
    assert len(dati["beneficiario"]) == 450
    assert len(dati["donazione"]) == 3385
    assert len(dati["donazione_riga"]) == 6818
    assert len(dati["scarto"]) == 1161
    assert len(dati["assegnazione_raw"]) == 4469
    assert not dati["giacenza"].duplicated(subset=["data_rilevazione", "punto_id", "categoria_id"]).any()
    return dati


@task(name="Carica dati")
def carica(dati):
    logger = get_run_logger()
    logger.info("Fase 4: CARICA - inserimento su Supabase nello schema solidale")

    engine = get_db_engine()
    conteggi = {}

    with engine.begin() as conn:
        # 1. Anagrafiche (ordine richiesto: punti, categorie, donatori, volontari, operatori, beneficiari)
        for tabella in [
            "punto_ritiro",
            "punto_apertura",
            "categoria_prodotto",
            "donatore",
            "volontario",
            "operatore",
            "beneficiario",
        ]:
            df_tab = dati[tabella]
            df_tab.to_sql(tabella, conn, schema="solidale", if_exists="append", index=False, method="multi", chunksize=500)
            conteggi[tabella] = len(df_tab)
            logger.info(f"[OK] solidale.{tabella}: {len(df_tab)} righe caricate")

        # 2. Donazioni e righe
        for tabella in ["donazione", "donazione_riga", "stato_donazione"]:
            df_tab = dati[tabella]
            df_tab.to_sql(tabella, conn, schema="solidale", if_exists="append", index=False, method="multi", chunksize=500)
            conteggi[tabella] = len(df_tab)
            logger.info(f"[OK] solidale.{tabella}: {len(df_tab)} righe caricate")

        # 3. Giacenze e scarti
        for tabella in ["giacenza", "scarto"]:
            df_tab = dati[tabella]
            df_tab.to_sql(tabella, conn, schema="solidale", if_exists="append", index=False, method="multi", chunksize=500)
            conteggi[tabella] = len(df_tab)
            logger.info(f"[OK] solidale.{tabella}: {len(df_tab)} righe caricate")

        # 4. Turni (slot) -> recupero ID generati -> Assegnazioni
        df_turno = dati["turno"]
        df_turno.to_sql("turno", conn, schema="solidale", if_exists="append", index=False, method="multi", chunksize=500)
        conteggi["turno"] = len(df_turno)
        logger.info(f"[OK] solidale.turno: {len(df_turno)} righe caricate")

        mappa_turni_db = pd.read_sql(
            text("SELECT id AS turno_id, punto_id, data::text AS data, fascia::text AS fascia FROM solidale.turno"),
            conn,
        )
        df_ass = dati["assegnazione_raw"].merge(
            mappa_turni_db, on=["punto_id", "data", "fascia"], how="inner"
        )[["id", "turno_id", "volontario_id", "ore_pianificate", "ore_effettive", "stato", "sostituto_id"]]
        assert len(df_ass) == len(dati["assegnazione_raw"]), "Mismatch mapping turno_id nelle assegnazioni"

        df_ass.to_sql("assegnazione", conn, schema="solidale", if_exists="append", index=False, method="multi", chunksize=500)
        conteggi["assegnazione"] = len(df_ass)
        logger.info(f"[OK] solidale.assegnazione: {len(df_ass)} righe caricate")

    logger.info("Caricamento completato senza errori di vincolo!")
    return conteggi


@flow(name="Pipeline ETL Locale", log_prints=True)
def etl_flow():
    logger = get_run_logger()
    logger.info("Avvio del flow principale...")

    dati_estratti = estrai()
    dati_puliti = pulisci(dati_estratti)
    dati_validati = valida(dati_puliti)
    conteggi = carica(dati_validati)

    logger.info(f"Flow terminato con successo! Conteggi: {conteggi}")
    return conteggi


if __name__ == "__main__":
    etl_flow()