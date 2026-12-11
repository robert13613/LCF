"""Verifica: gli script devono dare gli stessi numeri dei notebook W3_sostituti_rivisto e W3_trasferimenti_rivisto.

Uso:
    python -m modelli.verifica_sostituti_scadenze "<cartella con i csv>"
La cartella deve contenere turno.csv, giacenza.csv, scarto.csv, donazione.csv, donazione_riga.csv,
punto_ritiro.csv, beneficiario.csv (gli stessi di "dati nuovi").
"""

import os
import sys

import numpy as np
import pandas as pd

from modelli import salva_scadenze as ss
from modelli import sostituti as so

ATTESI = {
    "sostituti_hit3_2024": 53.52,
    "sostituti_n_test_2024": 71,
    "sostituti_righe_operativo": 444,
    "sostituti_primo_turno": ("T14024", ["V044", "V016", "V009"]),
    "scadenze_trasferimenti_lugott26": 115,
    "scadenze_kg_salvati_lugott26": 321.0,
    "scadenze_riduzione_lugott26": 19.9,
    "scadenze_kg_salvati_2anni": 2191.0,
    "scadenze_riduzione_2anni": 18.7,
}

risultati = []


def controlla(nome, ottenuto, atteso, tol=0.05):
    if isinstance(atteso, (int, float)) and isinstance(ottenuto, (int, float, np.floating)):
        ok = abs(float(ottenuto) - float(atteso)) <= tol
    else:
        ok = ottenuto == atteso
    risultati.append(ok)
    print(f"{'OK     ' if ok else 'DIVERSO'}  {nome}: ottenuto {ottenuto} | atteso {atteso}")


def hit_at_3(cand, col):
    """Come evaluate_ranking del notebook (stesso ordinamento)."""
    hits = []
    for _, g in cand.groupby("turno_id"):
        ranked = g.sort_values(col, ascending=False)["is_true_sub"].values
        pos = np.where(ranked == 1)[0]
        hits.append(int(len(pos) > 0 and pos[0] + 1 <= 3))
    return round(np.mean(hits) * 100, 2)


def verifica_sostituti(cartella):
    tur = pd.read_csv(os.path.join(cartella, "turno.csv"))
    tur["data"] = pd.to_datetime(tur["data"])
    volontari = sorted(tur["volontario_id"].unique())
    cal = so.prepara_calendario(tur, conta_sostituti=False)   # nel test il sostituto vero e' la risposta

    # 1. test storico lug-ott 2024 (modello A)
    inizio, fine = pd.Timestamp("2024-07-01"), pd.Timestamp("2024-10-31")
    st = so.prepara_statistiche(tur, prima_di=inizio)
    test = tur[(tur["data"] >= inizio) & (tur["data"] <= fine) & (tur["stato"] == "sostituito")]
    cand = so.tabella_candidati(test, st, cal, volontari)
    veri = test.set_index("id")["sostituto_id"]
    cand["is_true_sub"] = (cand["candidato"] == cand["turno_id"].map(veri)).astype(int)
    cand["score"] = so.punteggio_grezzo(cand)
    controlla("Sostituti, n. sostituzioni test lug-ott 2024", test["id"].nunique(), ATTESI["sostituti_n_test_2024"])
    controlla("Sostituti, hit@3 lug-ott 2024 (%)", hit_at_3(cand, "score"), ATTESI["sostituti_hit3_2024"])

    # 2. uso operativo: turni scoperti lug-ott 2026, primi 3 per turno
    cutoff = pd.Timestamp("2026-07-01")
    scoperti = tur[(tur["data"] >= cutoff) & (tur["stato"] == "scoperto")]
    righe = so.sostituti_per_assegnazione(scoperti, tur, oggi=cutoff, volontari=volontari, n=3, conta_sostituti=False)
    controlla("Sostituti, righe per i turni scoperti lug-ott 2026", len(righe), ATTESI["sostituti_righe_operativo"])
    primo = righe[righe["assegnazione_id"] == ATTESI["sostituti_primo_turno"][0]].sort_values("posizione")
    controlla("Sostituti, primi 3 per T14024", (ATTESI["sostituti_primo_turno"][0], list(primo["volontario_id"])),
              ATTESI["sostituti_primo_turno"])
    assert righe["punteggio"].between(0, 1).all(), "punteggio fuori da 0-1"
    assert righe["posizione"].between(1, 5).all(), "posizione fuori da 1-5"
    print("         esempio di riga per il DB:", righe.iloc[0].to_dict())

    # 3. rinforzo di un turno
    es = tur[(tur["data"] >= cutoff) & (tur["data"].dt.month == 8)].iloc[0]
    rinf = so.rinforzi_per_turno(es["punto_id"], es["data"], es["fascia"], tur, oggi=cutoff, volontari=volontari)
    gia_in_turno = set(tur[(tur["data"] == es["data"]) & (tur["fascia"] == es["fascia"])]["volontario_id"])
    controlla("Rinforzo, nessun proposto gia' in turno nella fascia", bool(set(rinf["volontario_id"]) & gia_in_turno), False)


def carica_scadenze(cartella):
    leggi = lambda f: pd.read_csv(os.path.join(cartella, f))
    return dict(giacenze=leggi("giacenza.csv"), scarti=leggi("scarto.csv"), donazioni=leggi("donazione.csv"),
                righe_donazione=leggi("donazione_riga.csv"), punti=leggi("punto_ritiro.csv"),
                beneficiari=leggi("beneficiario.csv"))


def simula(dati, inizio, fine, ricalibra_ogni_settimana=False, assorbimento="ottimistico"):
    """Come nel notebook: kg salvati = min(kg trasferiti, spreco reale da scadenza nei 7 giorni dopo)."""
    inizio, fine = pd.Timestamp(inizio), pd.Timestamp(fine)
    giac = dati["giacenze"].copy()
    giac["data_rilevazione"] = pd.to_datetime(giac["data_rilevazione"])
    sca = dati["scarti"].copy()
    sca["data"] = pd.to_datetime(sca["data"])
    sca = sca[sca["causale"] == "scaduto"]
    lunedi = sorted(giac.loc[(giac["data_rilevazione"] >= inizio) & (giac["data_rilevazione"] <= fine), "data_rilevazione"].unique())

    par = ss.calibra(**dati, prima_di=inizio)
    tutti = []
    for m in lunedi:
        if ricalibra_ogni_settimana:
            par = ss.calibra(**dati, prima_di=m)
        tdf = ss.suggerisci_settimana(giac[giac["data_rilevazione"] == m], m, par, assorbimento=assorbimento)
        tutti.append(tdf)
    tdf = pd.concat(tutti, ignore_index=True)

    sca_t = sca[(sca["data"] >= inizio) & (sca["data"] < fine + pd.Timedelta(days=7))]
    spreco = {}
    for m in lunedi:
        sub = sca_t[(sca_t["data"] >= m) & (sca_t["data"] < m + pd.Timedelta(days=7))]
        for k, v in sub.groupby(["punto_id", "categoria_id"])["kg"].sum().items():
            spreco[(m,) + k] = float(v)
    tot = sum(spreco.values())
    agg = tdf.groupby(["settimana", "da_punto_id", "categoria_id"])["kg"].sum()
    salvati = sum(min(kg, spreco.get(k, 0.0)) for k, kg in agg.items())

    # vincoli: mai fresco verso un punto senza frigo, mai verso un punto chiuso
    frigo = dati["punti"].set_index("id")["frigorifero"].astype(bool).to_dict()
    viol = int((tdf["richiede_frigo"] & ~tdf["a_punto_id"].map(frigo)).sum() + tdf["prossima_apertura_dest"].isna().sum())
    return tdf, round(salvati, 1), tot, viol


def verifica_scadenze(cartella):
    dati = carica_scadenze(cartella)

    tdf, salvati, tot, viol = simula(dati, "2026-07-01", "2026-10-31")
    controlla("Salva-scadenze, trasferimenti lug-ott 2026", len(tdf), ATTESI["scadenze_trasferimenti_lugott26"])
    controlla("Salva-scadenze, kg salvati lug-ott 2026", salvati, ATTESI["scadenze_kg_salvati_lugott26"])
    controlla("Salva-scadenze, riduzione spreco lug-ott 2026 (%)", round(salvati / tot * 100, 1), ATTESI["scadenze_riduzione_lugott26"])
    controlla("Salva-scadenze, violazioni", viol, 0)

    periodi = [("2024-11-01", "2025-02-28"), ("2025-03-01", "2025-06-30"), ("2025-07-01", "2025-10-31"),
               ("2025-11-01", "2026-02-28"), ("2026-03-01", "2026-06-30"), ("2026-07-01", "2026-10-31")]
    tot_s, tot_w = 0.0, 0.0
    for a, b in periodi:
        _, s, w, _ = simula(dati, a, b)
        tot_s += s
        tot_w += w
    controlla("Salva-scadenze, kg salvati sui due anni", round(tot_s, 1), ATTESI["scadenze_kg_salvati_2anni"])
    controlla("Salva-scadenze, riduzione sui due anni (%)", round(tot_s / tot_w * 100, 1), ATTESI["scadenze_riduzione_2anni"])

    # come girera' davvero: ricalibrazione ogni lunedi' con tutto lo storico disponibile (solo informativo)
    tdf_r, salvati_r, tot_r, viol_r = simula(dati, "2026-07-01", "2026-10-31", ricalibra_ogni_settimana=True)
    print(f"         info: ricalibrando ogni lunedi' -> {len(tdf_r)} trasferimenti, {salvati_r} kg salvati "
          f"({salvati_r / tot_r * 100:.1f}%), violazioni {viol_r}")

    # una settimana completa come la scrive il backend
    righe = ss.esegui(**dati, lunedi="2026-07-06")
    print(f"         esempio esegui(2026-07-06): {len(righe)} righe; prima riga:")
    print("         ", righe.iloc[0].to_dict())


if __name__ == "__main__":
    cartella = sys.argv[1] if len(sys.argv) > 1 else "."
    verifica_sostituti(cartella)
    verifica_scadenze(cartella)
    n_ok = sum(risultati)
    print(f"\n{n_ok}/{len(risultati)} controlli superati")
    sys.exit(0 if n_ok == len(risultati) else 1)
