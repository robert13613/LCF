"""Contratto API v0.2.3/v0.2.4 – le richieste del committente che riguardano volontari, donatori e operatori.

- Area volontario: GET /api/miei-turni, POST /api/turni/{turno_id}/adesione,
  POST /api/assegnazioni/{assegnazione_id}/assenza
- Chi attivare per un turno da rinforzare: GET /api/turni/{turno_id}/rinforzi
- Donazioni: POST /api/donazioni (anche il donatore), GET /api/donazioni,
  PATCH /api/donazioni/{donazione_id}
- Salva-scadenze: PATCH /api/trasferimenti/{trasferimento_id} (v0.2.4: Organizza, fatto, ignorato)
- calcola_equilibrio(): quota equa, copertura e forbice per /api/trasferimenti

Le query sono le stesse di docs/api/query_contratto.sql (sezioni 9, 15–20).
Il volontario e il donatore agiscono sempre per sé stessi: il codice viene dal token (soggetto_id).
"""
import os
import re
from datetime import date, timedelta
from typing import List, Literal, Optional

from fastapi import APIRouter, Body, Depends, Path, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from login.autenticazione import get_current_user
from server.server_web import ApiError, get_db

RUOLI_OPERATORE = ("admin", "operatore")
RUOLI_DONATORE = ("donatore",)

api = APIRouter(prefix="/api")


# ---------------------------------------------------------------------------
# Ruoli e data di riferimento
# ---------------------------------------------------------------------------
def richiedi_ruolo(*ruoli: str):
    """Dipendenza FastAPI: 403 se il ruolo dell'utente non è tra quelli ammessi."""
    def _controllo(utente: dict = Depends(get_current_user)) -> dict:
        if utente.get("ruolo") not in ruoli:
            raise ApiError(403, "ruolo_non_ammesso", "Il tuo ruolo non può usare questa funzione.")
        return utente
    return _controllo


def data_riferimento() -> date:
    """'Oggi' per l'area volontario: DATA_RIFERIMENTO del .env (per la demo) oppure la data di oggi."""
    valore = os.getenv("DATA_RIFERIMENTO", "").strip()
    return date.fromisoformat(valore) if valore else date.today()


def _soggetto(utente: dict, prefisso: str) -> str:
    soggetto = utente.get("soggetto_id") or ""
    if not soggetto.startswith(prefisso):
        raise ApiError(403, "account_senza_codice",
                       "L'account non è collegato a un codice valido: chiedi all'amministratore.")
    return soggetto


def _hhmm(valore) -> str:
    return valore.strftime("%H:%M") if valore is not None else None


def _turno_json(riga) -> dict:
    return {"turno_id": riga["id"], "punto_id": riga["punto_id"], "data": riga["data"].isoformat(),
            "fascia": riga["fascia"], "ora_inizio": _hhmm(riga["ora_inizio"]), "ora_fine": _hhmm(riga["ora_fine"])}


_RE_DATI_PERSONALI = [
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),                                   # email
    re.compile(r"(?:\+39\s?)?(?:\d[\s.-]?){8,11}\d"),                          # telefoni
    re.compile(r"\b[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]\b", re.IGNORECASE),  # codice fiscale
]


def togli_dati_personali(testo: Optional[str]) -> Optional[str]:
    if not testo:
        return None
    for regex in _RE_DATI_PERSONALI:
        testo = regex.sub("[omesso]", testo)
    return testo.strip() or None


# ---------------------------------------------------------------------------
# Fabbisogno relativo (quota equa) – usato da /api/scadenze e /api/trasferimenti
# ---------------------------------------------------------------------------
def calcola_equilibrio(db: Session, settimana: date) -> List[dict]:
    """Per ogni punto: kg previsti, persone servite, quota equa e copertura (dalla più bassa).

    quota_equa_kg = kg previsti nella rete × persone del punto ÷ persone della rete (punti con previsione).
    intervallo_basso / intervallo_alto = forbice 10–90% della previsione del punto (contratto v0.2.4).
    """
    righe = db.execute(text("""
        WITH eq AS (
          SELECT pt.id AS punto_id, pr.valore_previsto AS kg_previsti, pr.intervallo_basso, pr.intervallo_alto,
                 coalesce(b.persone, 0) AS persone
          FROM solidale.punto_ritiro pt
          LEFT JOIN LATERAL (
            SELECT x.valore_previsto, x.intervallo_basso, x.intervallo_alto FROM solidale.previsione x
            WHERE x.punto_id = pt.id AND x.periodo_inizio = :sett
              AND x.target = 'donato_kg' AND x.categoria_id IS NULL
            ORDER BY x.generata_il DESC LIMIT 1) pr ON true
          LEFT JOIN (
            SELECT punto_riferimento_id, sum(n_componenti) AS persone
            FROM solidale.beneficiario WHERE stato_scheda = 'attiva'
            GROUP BY punto_riferimento_id) b ON b.punto_riferimento_id = pt.id
        )
        SELECT punto_id, kg_previsti, intervallo_basso, intervallo_alto, persone,
               CASE WHEN kg_previsti IS NOT NULL THEN
                 sum(kg_previsti) OVER () * persone
                   / nullif(sum(persone) FILTER (WHERE kg_previsti IS NOT NULL) OVER (), 0) END AS quota
        FROM eq
    """), {"sett": settimana}).mappings().all()
    out = []
    for r in righe:
        quota = float(r["quota"]) if r["quota"] is not None else None
        kg = float(r["kg_previsti"]) if r["kg_previsti"] is not None else None
        copertura = round(kg / quota, 2) if kg is not None and quota else None
        lo, hi = r["intervallo_basso"], r["intervallo_alto"]
        out.append({"punto_id": r["punto_id"], "kg_previsti": round(kg, 1) if kg is not None else None,
                    "intervallo_basso": round(float(lo), 1) if lo is not None else None,
                    "intervallo_alto": round(float(hi), 1) if hi is not None else None,
                    "persone_servite": int(r["persone"]),
                    "quota_equa_kg": round(quota, 1) if quota is not None else None,
                    "copertura": copertura})
    return sorted(out, key=lambda x: (x["copertura"] is None, x["copertura"] or 0, x["punto_id"]))


# ---------------------------------------------------------------------------
# Chi attivare per un turno da rinforzare
# ---------------------------------------------------------------------------
@api.get("/turni/{turno_id}/rinforzi", tags=["Turni"])
def leggi_rinforzi(turno_id: int = Path(..., ge=1), db: Session = Depends(get_db),
                   utente: dict = Depends(richiedi_ruolo(*RUOLI_OPERATORE))):
    turno = db.execute(text("""
        SELECT t.*, rt.probabilita FROM solidale.turno t
        LEFT JOIN solidale.rischio_turno rt ON rt.turno_id = t.id WHERE t.id = :t
    """), {"t": turno_id}).mappings().first()
    if turno is None:
        raise ApiError(404, "non_trovato", f"Il turno {turno_id} non esiste.")
    righe = db.execute(text("""
        SELECT row_number() OVER (ORDER BY r.posizione) AS posizione, r.volontario_id,
               ar.nome_o_ragione_sociale AS nome, r.punteggio, r.motivi
        FROM solidale.rinforzo_suggerito r
        LEFT JOIN riservato.anagrafica_riservata ar ON ar.soggetto_id = r.volontario_id
        WHERE r.turno_id = :t
          -- chi nel frattempo è già in turno nella stessa data e fascia (es. dopo "Ci sono") non va più proposto
          AND NOT EXISTS (
              SELECT 1 FROM solidale.assegnazione x JOIN solidale.turno tx ON tx.id = x.turno_id
              WHERE x.volontario_id = r.volontario_id AND x.stato <> 'scoperto'
                AND tx.data = :data AND tx.fascia = :fascia)
        ORDER BY r.posizione
    """), {"t": turno_id, "data": turno["data"], "fascia": turno["fascia"]}).mappings().all()
    return {
        "turno": _turno_json(turno),
        "probabilita_scoperto": round(float(turno["probabilita"]), 3) if turno["probabilita"] is not None else None,
        "rinforzi": [{"posizione": r["posizione"], "volontario_id": r["volontario_id"], "nome": r["nome"],
                      "punteggio": round(float(r["punteggio"]), 3), "motivi": list(r["motivi"] or [])}
                     for r in righe],
    }


# ---------------------------------------------------------------------------
# Area volontario
# ---------------------------------------------------------------------------
@api.get("/miei-turni", tags=["Area volontario"])
def leggi_miei_turni(dal: Optional[date] = Query(None), giorni: int = Query(14, ge=1, le=28),
                     db: Session = Depends(get_db), utente: dict = Depends(richiedi_ruolo("volontario"))):
    vol = _soggetto(utente, "V")
    oggi = data_riferimento()
    inizio = dal or (oggi - timedelta(days=oggi.weekday()))
    fine = inizio + timedelta(days=giorni - 1)
    par = {"vol": vol, "dal": inizio, "al": fine}

    miei = db.execute(text("""
        SELECT t.*, a.id AS assegnazione_id, a.stato,
               (SELECT count(*) FROM solidale.assegnazione x
                 WHERE x.turno_id = t.id AND x.stato <> 'scoperto') AS in_turno
        FROM solidale.assegnazione a JOIN solidale.turno t ON t.id = a.turno_id
        WHERE a.volontario_id = :vol AND t.data BETWEEN :dal AND :al
        ORDER BY t.data, t.fascia
    """), par).mappings().all()

    serve = db.execute(text("""
        WITH punti_vol AS (
          SELECT punto_preferito_id AS punto_id FROM solidale.volontario WHERE id = :vol
          UNION
          SELECT DISTINCT t.punto_id FROM solidale.assegnazione a
          JOIN solidale.turno t ON t.id = a.turno_id WHERE a.volontario_id = :vol
        ), miei AS (
          SELECT t.data, t.fascia FROM solidale.assegnazione a JOIN solidale.turno t ON t.id = a.turno_id
          WHERE a.volontario_id = :vol AND t.data BETWEEN :dal AND :al
        )
        SELECT t.*,
               (SELECT count(*) FROM solidale.assegnazione x
                 WHERE x.turno_id = t.id AND x.stato <> 'scoperto') AS in_turno,
               EXISTS (SELECT 1 FROM solidale.rinforzo_suggerito r
                       WHERE r.turno_id = t.id AND r.volontario_id = :vol) AS consigliato
        FROM solidale.turno t
        LEFT JOIN solidale.rischio_turno rt ON rt.turno_id = t.id
        WHERE t.data BETWEEN :dal AND :al
          AND t.punto_id IN (SELECT punto_id FROM punti_vol WHERE punto_id IS NOT NULL)
          AND (coalesce(rt.da_rinforzare, false)
               OR EXISTS (SELECT 1 FROM solidale.assegnazione a WHERE a.turno_id = t.id AND a.stato = 'scoperto'))
          AND NOT EXISTS (SELECT 1 FROM miei m WHERE m.data = t.data AND m.fascia = t.fascia)
        ORDER BY consigliato DESC, t.data, t.fascia
    """), par).mappings().all()

    punto_pref = db.execute(text("SELECT punto_preferito_id FROM solidale.volontario WHERE id = :vol"),
                            par).scalar()
    return {
        "volontario_id": vol, "punto_preferito_id": punto_pref,
        "dal": inizio.isoformat(), "al": fine.isoformat(),
        "miei_turni": [{**_turno_json(r), "assegnazione_id": r["assegnazione_id"], "stato": r["stato"],
                        "in_turno": int(r["in_turno"])} for r in miei],
        "serve_una_mano": [{**_turno_json(r), "in_turno": int(r["in_turno"]), "consigliato": bool(r["consigliato"])}
                           for r in serve],
    }


@api.post("/turni/{turno_id}/adesione", status_code=201, tags=["Area volontario"])
def aderisci_turno(turno_id: int = Path(..., ge=1), db: Session = Depends(get_db),
                   utente: dict = Depends(richiedi_ruolo("volontario"))):
    vol = _soggetto(utente, "V")
    turno = db.execute(text("SELECT * FROM solidale.turno WHERE id = :t"), {"t": turno_id}).mappings().first()
    if turno is None:
        raise ApiError(404, "non_trovato", f"Il turno {turno_id} non esiste.")
    if turno["data"] < data_riferimento():
        raise ApiError(422, "turno_passato", f"Il turno del {turno['data']:%d/%m} è già passato.")
    attivo = db.execute(text("SELECT attivo FROM solidale.volontario WHERE id = :v"), {"v": vol}).scalar()
    if not attivo:
        raise ApiError(422, "volontario_non_attivo", "Il tuo profilo di volontario non è attivo.")

    nuova = db.execute(text("""
        INSERT INTO solidale.assegnazione (turno_id, volontario_id, ore_pianificate, stato)
        SELECT t.id, :vol, round(extract(epoch FROM (t.ora_fine - t.ora_inizio)) / 3600.0, 1), 'pianificato'
        FROM solidale.turno t
        WHERE t.id = :t
          AND NOT EXISTS (SELECT 1 FROM solidale.assegnazione a2 JOIN solidale.turno t2 ON t2.id = a2.turno_id
                          WHERE a2.volontario_id = :vol AND t2.data = t.data AND t2.fascia = t.fascia)
        RETURNING id, volontario_id, stato, ore_pianificate
    """), {"t": turno_id, "vol": vol}).mappings().first()
    if nuova is None:
        db.rollback()
        raise ApiError(409, "gia_impegnato", f"Sei già in turno il {turno['data']:%d/%m} di {turno['fascia']}.")
    db.commit()
    return {
        "assegnazione": {"assegnazione_id": nuova["id"], "volontario_id": nuova["volontario_id"], "nome": None,
                         "stato": nuova["stato"], "sostituto_id": None,
                         "ore_pianificate": float(nuova["ore_pianificate"])},
        "turno": _turno_json(turno),
    }


class NuovaAssenza(BaseModel):
    motivo: Optional[str] = Field(None, max_length=300)


@api.post("/assegnazioni/{assegnazione_id}/assenza", tags=["Area volontario"])
def segnala_assenza(assegnazione_id: str = Path(..., pattern=r"^T\d{5}$"),
                    body: Optional[NuovaAssenza] = Body(None),
                    db: Session = Depends(get_db), utente: dict = Depends(richiedi_ruolo("volontario"))):
    vol = _soggetto(utente, "V")
    ass = db.execute(text("""
        SELECT a.*, t.data, t.punto_id FROM solidale.assegnazione a
        JOIN solidale.turno t ON t.id = a.turno_id WHERE a.id = :a
    """), {"a": assegnazione_id}).mappings().first()
    if ass is None:
        raise ApiError(404, "non_trovato", f"L'assegnazione {assegnazione_id} non esiste.")
    if ass["volontario_id"] != vol:
        raise ApiError(403, "non_autorizzato", "Puoi segnalare un'assenza solo per i tuoi turni.")
    if ass["data"] < data_riferimento():
        raise ApiError(422, "assenza_non_valida", f"Il turno del {ass['data']:%d/%m} è già passato.")
    if ass["stato"] not in ("pianificato", "coperto", "parziale"):
        raise ApiError(422, "assenza_non_valida", f"Il turno risulta già {ass['stato']}.")

    db.execute(text("""
        UPDATE solidale.assegnazione SET stato = 'scoperto', ore_effettive = NULL WHERE id = :a
    """), {"a": assegnazione_id})
    segnalazione_id = db.execute(text("""
        INSERT INTO solidale.segnalazione (origine, autore_ruolo, categoria, priorita, testo_anonimizzato,
                                           punto_id, turno_id)
        VALUES ('app', 'volontario', 'turno_scoperto', 'alta', :testo, :punto, :turno)
        RETURNING id
    """), {"testo": togli_dati_personali(body.motivo if body else None),
           "punto": ass["punto_id"], "turno": ass["turno_id"]}).scalar()
    db.commit()
    return {
        "assegnazione": {"assegnazione_id": assegnazione_id, "volontario_id": vol, "nome": None,
                         "stato": "scoperto", "sostituto_id": None,
                         "ore_pianificate": float(ass["ore_pianificate"])},
        "segnalazione_id": segnalazione_id,
    }


# ---------------------------------------------------------------------------
# Donazioni
# ---------------------------------------------------------------------------
class RigaNuovaDonazione(BaseModel):
    categoria_id: int
    prodotto: str = Field(..., min_length=1, max_length=200)
    quantita: float = Field(..., gt=0)
    unita: Literal["kg", "pz"]


class NuovaDonazione(BaseModel):
    donatore_id: Optional[str] = Field(None, pattern=r"^D\d{3}$")
    punto_id: str = Field(..., pattern=r"^PR\d{2}$")
    data: date
    righe: List[RigaNuovaDonazione] = Field(..., min_length=1)
    nota: Optional[str] = Field(None, max_length=500)


class AggiornamentoStatoDonazione(BaseModel):
    stato: Literal["accettata", "rifiutata", "ritiro_programmato", "ricevuta", "annullata"]
    nota: Optional[str] = Field(None, max_length=500)


PASSAGGI_AMMESSI = {
    "offerta": {"accettata", "rifiutata"},
    "accettata": {"ritiro_programmato", "ricevuta", "annullata"},
    "ritiro_programmato": {"ricevuta", "annullata"},
}


def _donazioni_json(db: Session, where: str, par: dict) -> List[dict]:
    righe = db.execute(text(f"""
        SELECT d.id, d.data, d.donatore_id, d.punto_id, d.canale, d.stato_corrente,
               coalesce((SELECT json_agg(json_build_object(
                   'categoria_id', r.categoria_id, 'categoria', c.nome, 'prodotto', r.prodotto_originale,
                   'quantita', r.quantita, 'unita', r.unita, 'kg', r.kg, 'kg_stimato', r.kg_stimato) ORDER BY r.id)
                 FROM solidale.donazione_riga r JOIN solidale.categoria_prodotto c ON c.id = r.categoria_id
                 WHERE r.donazione_id = d.id), '[]'::json) AS righe
        FROM solidale.donazione d
        WHERE {where}
        ORDER BY d.data DESC, d.id DESC
    """), par).mappings().all()
    out = []
    for d in righe:
        righe_d = [{**r, "quantita": float(r["quantita"]), "kg": float(r["kg"])} for r in d["righe"]]
        out.append({"id": d["id"], "data": d["data"].isoformat(), "donatore_id": d["donatore_id"],
                    "punto_id": d["punto_id"], "canale": d["canale"], "stato_corrente": d["stato_corrente"],
                    "kg_totali": round(sum(r["kg"] for r in righe_d), 1), "righe": righe_d})
    return out


@api.post("/donazioni", status_code=201, tags=["Donazioni"])
def crea_donazione(body: NuovaDonazione, db: Session = Depends(get_db),
                   utente: dict = Depends(richiedi_ruolo(*RUOLI_OPERATORE, *RUOLI_DONATORE))):
    donatore_id = _soggetto(utente, "D") if utente["ruolo"] in RUOLI_DONATORE else body.donatore_id
    if not db.execute(text("SELECT 1 FROM solidale.punto_ritiro WHERE id = :p"), {"p": body.punto_id}).scalar():
        raise ApiError(422, "dati_non_validi", f"Il punto {body.punto_id} non esiste.")
    if donatore_id and not db.execute(text("SELECT 1 FROM solidale.donatore WHERE id = :d"),
                                      {"d": donatore_id}).scalar():
        raise ApiError(422, "dati_non_validi", f"Il donatore {donatore_id} non esiste.")

    categorie = {r["id"]: r for r in db.execute(text(
        "SELECT id, nome, peso_medio_pz_kg FROM solidale.categoria_prodotto")).mappings().all()}
    for r in body.righe:
        cat = categorie.get(r.categoria_id)
        if cat is None:
            raise ApiError(422, "dati_non_validi", f"La categoria {r.categoria_id} non esiste.")
        if r.unita == "pz" and cat["peso_medio_pz_kg"] is None:
            raise ApiError(422, "dati_non_validi", f"La categoria {cat['nome']} si inserisce in kg, non in pezzi.")

    donazione_id = db.execute(text("""
        INSERT INTO solidale.donazione (data, donatore_id, punto_id, canale, stato_corrente)
        VALUES (:data, :don, :punto, 'app', 'offerta') RETURNING id
    """), {"data": body.data, "don": donatore_id, "punto": body.punto_id}).scalar()
    for r in body.righe:
        db.execute(text("""
            INSERT INTO solidale.donazione_riga
                (donazione_id, categoria_id, prodotto_originale, quantita, unita, kg, kg_stimato)
            SELECT :did, c.id, :prod, :qta, CAST(:unita AS solidale.unita_misura),
                   CASE WHEN :unita = 'kg' THEN CAST(:qta AS numeric) ELSE round(CAST(:qta AS numeric) * c.peso_medio_pz_kg, 2) END,
                   :unita = 'pz'
            FROM solidale.categoria_prodotto c WHERE c.id = :cid
        """), {"did": donazione_id, "cid": r.categoria_id, "prod": r.prodotto, "qta": r.quantita, "unita": r.unita})
    db.execute(text("""
        INSERT INTO solidale.stato_donazione (donazione_id, stato, utente_id, nota)
        VALUES (:did, 'offerta', :uid, :nota)
    """), {"did": donazione_id, "uid": utente["id"], "nota": togli_dati_personali(body.nota)})
    db.commit()
    return _donazioni_json(db, "d.id = :id", {"id": donazione_id})[0]


@api.get("/donazioni", tags=["Donazioni"])
def elenca_donazioni(punto: Optional[str] = Query(None, pattern=r"^PR\d{2}$"),
                     stato: Optional[Literal["offerta", "accettata", "rifiutata", "ritiro_programmato",
                                             "ricevuta", "annullata"]] = Query(None),
                     db: Session = Depends(get_db),
                     utente: dict = Depends(richiedi_ruolo(*RUOLI_OPERATORE, *RUOLI_DONATORE))):
    condizioni, par = ["d.canale = 'app'"], {}
    if utente["ruolo"] in RUOLI_DONATORE:
        condizioni.append("d.donatore_id = :soggetto")
        par["soggetto"] = _soggetto(utente, "D")
    if punto:
        condizioni.append("d.punto_id = :punto")
        par["punto"] = punto
    if stato:
        condizioni.append("d.stato_corrente = CAST(:stato AS solidale.stato_donazione_t)")
        par["stato"] = stato
    return {"donazioni": _donazioni_json(db, " AND ".join(condizioni), par)}


@api.patch("/donazioni/{donazione_id}", tags=["Donazioni"])
def aggiorna_stato_donazione(body: AggiornamentoStatoDonazione,
                             donazione_id: str = Path(..., pattern=r"^DON-\d{5}$"),
                             db: Session = Depends(get_db),
                             utente: dict = Depends(richiedi_ruolo(*RUOLI_OPERATORE))):
    attuale = db.execute(text("SELECT stato_corrente FROM solidale.donazione WHERE id = :id"),
                         {"id": donazione_id}).scalar()
    if attuale is None:
        raise ApiError(404, "non_trovato", f"La donazione {donazione_id} non esiste.")
    if body.stato not in PASSAGGI_AMMESSI.get(attuale, set()):
        raise ApiError(409, "passaggio_non_ammesso", f"{donazione_id} è {attuale}: non può diventare {body.stato}.")
    db.execute(text("""
        INSERT INTO solidale.stato_donazione (donazione_id, stato, utente_id, nota)
        VALUES (:id, CAST(:stato AS solidale.stato_donazione_t), :uid, :nota)
    """), {"id": donazione_id, "stato": body.stato, "uid": utente["id"], "nota": togli_dati_personali(body.nota)})
    db.commit()
    return _donazioni_json(db, "d.id = :id", {"id": donazione_id})[0]


# ---------------------------------------------------------------------------
# Salva-scadenze: l'operatore gestisce un trasferimento suggerito (contratto v0.2.4)
# ---------------------------------------------------------------------------
class AggiornamentoStatoTrasferimento(BaseModel):
    stato: Literal["avvisato", "fatto", "ignorato"]


PASSAGGI_TRASFERIMENTO = {
    "suggerito": {"avvisato", "fatto", "ignorato"},
    "avvisato": {"fatto", "ignorato"},
}


@api.patch("/trasferimenti/{trasferimento_id}", tags=["Scadenze"])
def aggiorna_stato_trasferimento(body: AggiornamentoStatoTrasferimento,
                                 trasferimento_id: int = Path(..., ge=1), db: Session = Depends(get_db),
                                 utente: dict = Depends(richiedi_ruolo(*RUOLI_OPERATORE))):
    """Organizza (avvisato), fatto o ignorato. I trasferimenti fatti entrano nei kg salvati di /api/impatto
    e il passo settimanale non li cancella quando viene rilanciato."""
    attuale = db.execute(text("SELECT stato::text FROM solidale.trasferimento_suggerito WHERE id = :id"),
                         {"id": trasferimento_id}).scalar()
    if attuale is None:
        raise ApiError(404, "non_trovato", f"Il trasferimento {trasferimento_id} non esiste.")
    if body.stato not in PASSAGGI_TRASFERIMENTO.get(attuale, set()):
        raise ApiError(409, "passaggio_non_ammesso",
                       f"Il trasferimento {trasferimento_id} è {attuale}: non può diventare {body.stato}.")
    db.execute(text("""
        UPDATE solidale.trasferimento_suggerito SET stato = CAST(:stato AS solidale.stato_trasferimento)
        WHERE id = :id
    """), {"id": trasferimento_id, "stato": body.stato})
    db.commit()
    return {"id": trasferimento_id, "stato": body.stato}
