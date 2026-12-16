import os
import re
import sys
from pathlib import Path
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Literal
from fastapi import APIRouter, Depends, Path as PathParameter, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

# Assicura che Python trovi la cartella CollegamentoDB anche se avviato da sottocartelle
sys.path.append(str(Path(__file__).resolve().parents[1]))

from CollegamentoDB.collegamentoDB import db
from WRDati.lettura_dati import (
    ErroreLetturaDati,
    leggi_segnalazioni as leggi_segnalazioni_db,
)
from WRDati.scrittura_dati import (
    AggiornamentoStatoSegnalazione,
    ErroreScritturaDati,
    NuovaSegnalazione,
    aggiorna_stato_segnalazione,
    inserisci_segnalazione,
)


def get_db():
    sessione = db.get_session()
    try:
        yield sessione
    finally:
        sessione.close()


class ApiError(Exception):
    def __init__(self, status_code: int, codice: str, messaggio: str):
        self.status_code = status_code
        self.codice = codice
        self.messaggio = messaggio


class DettaglioErroreApi(BaseModel):
    codice: str
    messaggio: str


class RispostaErroreApi(BaseModel):
    errore: DettaglioErroreApi


class PeriodoImpattoResponse(BaseModel):
    da: str
    a: str


class TotaliImpattoResponse(BaseModel):
    kg_recuperati: float
    kg_distribuiti_stimati: float
    kg_scartati: float
    tasso_spreco: Optional[float]
    pasti_equivalenti: int
    ore_volontariato: float
    tasso_scopertura_turni: Optional[float]
    nuclei_attivi: int
    persone_raggiunte: int
    minori_raggiunti: int


class MeseImpattoResponse(BaseModel):
    mese: str
    kg_recuperati: float
    kg_distribuiti_stimati: float
    kg_scartati: float
    pasti_equivalenti: int
    ore_volontariato: float
    tasso_scopertura_turni: Optional[float]


class IpotesiImpattoResponse(BaseModel):
    kg_per_pasto: float
    note: List[str]


class VolontariImpattoResponse(BaseModel):
    volontari_attivi: int
    turni_coperti: int
    ore_volontariato: float
    sostituzioni: int


class SalvaScadenzeImpattoResponse(BaseModel):
    trasferimenti_suggeriti: int
    trasferimenti_fatti: int
    kg_trasferiti: float
    riduzione_spreco_stimata: Optional[float]


class SentimentBeneficiariResponse(BaseModel):
    negativo: int
    neutro: int
    positivo: int


class CitazioneBeneficiariResponse(BaseModel):
    mese: str
    punto_id: Optional[str]
    voto: Optional[int]
    testo_anonimizzato: str


class VoceBeneficiariResponse(BaseModel):
    n_messaggi: int
    voto_medio: Optional[float]
    sentiment: SentimentBeneficiariResponse
    citazioni: List[CitazioneBeneficiariResponse]


class ImpattoResponse(BaseModel):
    periodo: PeriodoImpattoResponse
    punto_id: Optional[str]
    totali: TotaliImpattoResponse
    mensile: List[MeseImpattoResponse]
    volontari: VolontariImpattoResponse
    salva_scadenze: SalvaScadenzeImpattoResponse
    voce_beneficiari: VoceBeneficiariResponse
    ipotesi: IpotesiImpattoResponse


class NuovaSostituzione(BaseModel):
    sostituto_id: str = Field(..., pattern=r"^V\d{3}$")


class NuovoFeedback(BaseModel):
    ruolo_autore: Literal["volontario", "beneficiario", "donatore", "visitatore"]
    punto_id: Optional[str] = Field(None, pattern=r"^PR\d{2}$")
    voto: int = Field(..., ge=1, le=5)
    commento: Optional[str] = Field(None, max_length=2000)


class RigaNuovaDonazione(BaseModel):
    categoria_id: int
    prodotto: str = Field(..., min_length=1, max_length=200)
    quantita: float = Field(..., gt=0)
    unita: Literal["kg", "pz"]


class NuovaDonazione(BaseModel):
    donatore_id: str = Field(..., pattern=r"^D\d{3}$")
    punto_id: str = Field(..., pattern=r"^PR\d{2}$")
    data: date
    righe: List[RigaNuovaDonazione] = Field(..., min_length=1)
    nota: Optional[str] = Field(None, max_length=1000)


class NuovaGiacenza(BaseModel):
    punto: str = Field(..., pattern=r"^PR\d{2}$")
    data_rilevazione: date
    categoria_id: int = Field(..., gt=0)
    quantita: Decimal = Field(..., gt=0)
    unita: Literal["kg", "pz"]
    scadenza_piu_vicina: Optional[date] = None


class NuovoScarto(BaseModel):
    punto: str = Field(..., pattern=r"^PR\d{2}$")
    data: date
    categoria_id: int = Field(..., gt=0)
    prodotto: str = Field(..., min_length=1, max_length=200)
    quantita: Decimal = Field(..., gt=0)
    unita: Literal["kg", "pz"]
    causale: Literal["scaduto", "non_idoneo", "danneggiato"]
    operatore: str = Field(..., pattern=r"^OP\d{2}$")


class GiacenzaRegistrata(BaseModel):
    data_rilevazione: date
    punto: str
    categoria_id: int
    quantita: float
    unita: Literal["kg", "pz"]
    kg: float
    kg_stimato: bool
    scadenza_piu_vicina: Optional[date]


class ScartoRegistrato(BaseModel):
    id: int
    data: date
    punto: str
    categoria_id: int
    prodotto: str
    quantita: float
    unita: Literal["kg", "pz"]
    kg: float
    kg_stimato: bool
    causale: Literal["scaduto", "non_idoneo", "danneggiato"]
    operatore: str


def risolvi_settimana(db: Session, settimana: Optional[date]) -> date:
    if settimana is not None:
        if settimana.weekday() != 0:
            giorni_it = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
            giorno_nome = giorni_it[settimana.weekday()]
            raise ApiError(
                400,
                "parametro_non_valido",
                f"settimana deve essere un lunedì: {settimana.isoformat()} è un {giorno_nome}."
            )
        return settimana

    # Demo: con DATA_RIFERIMENTO nel .env la settimana di default è quella della demo,
    # come già fa l'area volontario. Senza, resta l'ultima settimana nel database.
    riferimento = os.getenv("DATA_RIFERIMENTO", "").strip()
    if riferimento:
        rif = date.fromisoformat(riferimento)
        return date.fromordinal(rif.toordinal() - rif.weekday())

    ultima = db.execute(text("""
        SELECT MAX(data_rilevazione)
        FROM solidale.giacenza
        WHERE EXTRACT(ISODOW FROM data_rilevazione) = 1;
    """)).scalar()
    if not ultima:
        oggi = date.today()
        return date.fromordinal(oggi.toordinal() - oggi.weekday())
    return ultima


def verifica_punto(db: Session, punto_id: str):
    esiste = db.execute(
        text("SELECT 1 FROM solidale.punto_ritiro WHERE id = :p;"),
        {"p": punto_id}
    ).scalar()
    if not esiste:
        raise ApiError(404, "non_trovato", f"Il punto {punto_id} non esiste.")


def anonimizza_testo(testo: Optional[str]) -> Optional[str]:
    if not testo:
        return testo

    testo = re.sub(
        r"\b[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]\b",
        "[CF]",
        testo,
        flags=re.IGNORECASE
    )

    testo = re.sub(
        r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
        "[EMAIL]",
        testo
    )

    testo = re.sub(
        r"(?:\+39\s?)?(?:0\d{1,3}[\s.-]?\d{5,8}|3\d{2}[\s.-]?\d{6,7})\b",
        "[TELEFONO]",
        testo
    )
    return testo


api = APIRouter(prefix="/api")


@api.get("/anagrafiche", tags=["Comuni"])
def leggi_anagrafiche(db: Session = Depends(get_db)):
    punti = db.execute(text("""
        SELECT id, nome, comune, frigorifero, capienza_kg
        FROM solidale.punto_ritiro
        ORDER BY id;
    """)).mappings().all()

    categorie = db.execute(text("""
        SELECT id, nome, macro, unita_standard, deperibile, richiede_frigo
        FROM solidale.categoria_prodotto
        ORDER BY id;
    """)).mappings().all()

    date_bounds = db.execute(text("""
        SELECT MIN(data_rilevazione) AS prima, MAX(data_rilevazione) AS ultima
        FROM solidale.giacenza
        WHERE EXTRACT(ISODOW FROM data_rilevazione) = 1;
    """)).mappings().first()

    return {
        "punti": [dict(p) for p in punti],
        "categorie": [dict(c) for c in categorie],
        "settimane": {
            "prima": date_bounds["prima"].isoformat() if date_bounds and date_bounds["prima"] else None,
            "ultima": date_bounds["ultima"].isoformat() if date_bounds and date_bounds["ultima"] else None
        }
    }


@api.get("/scadenze", tags=["Scadenze"])
def leggi_scadenze(
    punto: str = Query(..., pattern=r"^PR\d{2}$"),
    settimana: Optional[date] = Query(None),
    db: Session = Depends(get_db)
):
    """Contratto v0.2.3: giacenze FEFO del punto + previsione_arrivi con quota equa (query 2 di query_contratto.sql)."""
    verifica_punto(db, punto)
    sett = risolvi_settimana(db, settimana)
    return db.execute(text(SQL_SCADENZE), {"punto": punto, "sett": sett}).scalar()


SQL_SCADENZE = """
WITH par AS (
  SELECT CAST(:punto AS text) AS punto,
         CAST(:sett AS date) AS sett,
         (SELECT valore FROM solidale.parametro WHERE chiave = 'giorni_urgenza_alta')  AS g_alta,
         (SELECT valore FROM solidale.parametro WHERE chiave = 'giorni_urgenza_media') AS g_media
), righe AS (
  SELECT g.categoria_id, c.nome AS categoria, g.kg, (g.unita = 'pz') AS kg_stimato,
         g.scadenza_piu_vicina, g.scadenza_piu_vicina - p.sett AS giorni, c.richiede_frigo,
         CASE WHEN g.scadenza_piu_vicina IS NULL          THEN 'nessuna'
              WHEN g.scadenza_piu_vicina - p.sett < 0       THEN 'scaduta'
              WHEN g.scadenza_piu_vicina - p.sett <= p.g_alta  THEN 'alta'
              WHEN g.scadenza_piu_vicina - p.sett <= p.g_media THEN 'media'
              ELSE 'bassa' END AS urgenza
  FROM solidale.giacenza g
  JOIN solidale.categoria_prodotto c ON c.id = g.categoria_id
  JOIN par p ON g.punto_id = p.punto AND g.data_rilevazione = p.sett
  WHERE g.kg > 0
), prev AS (
  -- previsione degli arrivi (Ridge S) per la settimana che inizia il lunedì richiesto; la più recente
  SELECT pr.valore_previsto, pr.intervallo_basso, pr.intervallo_alto, pr.modello, pr.versione
  FROM solidale.previsione pr JOIN par p
    ON pr.punto_id = p.punto AND pr.periodo_inizio = p.sett
   AND pr.target = 'donato_kg' AND pr.categoria_id IS NULL
  ORDER BY pr.generata_il DESC
  LIMIT 1
), eq AS (
  -- quota equa: i kg previsti nella rete divisi in proporzione alle persone servite (schede attive)
  SELECT pt.id AS punto_id, pr.valore_previsto AS kg_previsti, coalesce(b.persone, 0) AS persone
  FROM solidale.punto_ritiro pt
  CROSS JOIN par p
  LEFT JOIN LATERAL (
    SELECT x.valore_previsto FROM solidale.previsione x
    WHERE x.punto_id = pt.id AND x.periodo_inizio = p.sett
      AND x.target = 'donato_kg' AND x.categoria_id IS NULL
    ORDER BY x.generata_il DESC LIMIT 1) pr ON true
  LEFT JOIN (
    SELECT punto_riferimento_id, sum(n_componenti) AS persone
    FROM solidale.beneficiario WHERE stato_scheda = 'attiva'
    GROUP BY punto_riferimento_id) b ON b.punto_riferimento_id = pt.id
), equilibrio AS (
  SELECT punto_id, kg_previsti, persone,
         CASE WHEN kg_previsti IS NOT NULL THEN
           sum(kg_previsti) OVER () * persone
             / nullif(sum(persone) FILTER (WHERE kg_previsti IS NOT NULL) OVER (), 0) END AS quota
  FROM eq
)
SELECT json_build_object(
  'punto_id', (SELECT punto FROM par),
  'settimana', (SELECT sett FROM par),
  'righe', coalesce((SELECT json_agg(json_build_object(
              'categoria_id', categoria_id, 'categoria', categoria, 'kg', round(kg, 1),
              'kg_stimato', kg_stimato, 'scadenza_piu_vicina', scadenza_piu_vicina,
              'giorni_alla_scadenza', giorni, 'urgenza', urgenza, 'richiede_frigo', richiede_frigo)
            ORDER BY giorni NULLS LAST, categoria) FROM righe), '[]'::json),
  'totali', (SELECT json_build_object(
              'kg_in_giacenza',  round(coalesce(sum(kg), 0), 1),
              'kg_urgenza_alta', round(coalesce(sum(kg) FILTER (WHERE urgenza = 'alta'), 0), 1),
              'kg_scaduti',      round(coalesce(sum(kg) FILTER (WHERE urgenza = 'scaduta'), 0), 1))
            FROM righe),
  'previsione_arrivi', (SELECT json_build_object(
              'kg_previsti', round(valore_previsto, 1),
              'intervallo_basso', round(intervallo_basso, 1), 'intervallo_alto', round(intervallo_alto, 1),
              'modello', modello, 'versione', versione,
              'persone_servite', e.persone,
              'quota_equa_kg', round(e.quota, 1),
              'copertura', round(e.kg_previsti / nullif(e.quota, 0), 2))
            FROM prev LEFT JOIN equilibrio e ON e.punto_id = (SELECT punto FROM par))
) AS risposta
"""


@api.get("/trasferimenti", tags=["Scadenze"])
def leggi_trasferimenti(
    punto: Optional[str] = Query(None, pattern=r"^PR\d{2}$"),
    settimana: Optional[date] = Query(None),
    db: Session = Depends(get_db)
):
    if punto:
        verifica_punto(db, punto)
    sett = risolvi_settimana(db, settimana)

    query_str = """
        SELECT
            tr.id,
            tr.da_punto_id,
            tr.a_punto_id,
            tr.categoria_id,
            c.nome AS categoria,
            tr.kg,
            tr.scadenza_piu_vicina,
            tr.motivo,
            tr.messaggio_volontari,
            tr.volontari_suggeriti,
            tr.stato
        FROM solidale.trasferimento_suggerito tr
        JOIN solidale.categoria_prodotto c ON c.id = tr.categoria_id
        WHERE tr.settimana = :sett
    """
    params = {"sett": sett}
    if punto:
        query_str += " AND (tr.da_punto_id = :punto OR tr.a_punto_id = :punto)"
        params["punto"] = punto
    query_str += " ORDER BY tr.scadenza_piu_vicina ASC;"

    rows = db.execute(text(query_str), params).mappings().all()
    trasferimenti = []
    for r in rows:
        vol_list = r["volontari_suggeriti"] or []
        trasferimenti.append({
            "id": r["id"],
            "da_punto_id": r["da_punto_id"],
            "a_punto_id": r["a_punto_id"],
            "categoria_id": r["categoria_id"],
            "categoria": r["categoria"],
            "kg": round(float(r["kg"]), 1),
            "scadenza_piu_vicina": r["scadenza_piu_vicina"].isoformat() if r["scadenza_piu_vicina"] else None,
            "motivo": r["motivo"],
            "messaggio_volontari": r["messaggio_volontari"],
            "volontari_suggeriti": [{"volontario_id": vid, "nome": None} for vid in vol_list],
            "stato": r["stato"]
        })

    from server.area_utenti import calcola_equilibrio  # import qui: area_utenti importa già da questo file
    return {
        "settimana": sett.isoformat(),
        "equilibrio_punti": calcola_equilibrio(db, sett),
        "trasferimenti": trasferimenti
    }


@api.get("/turni", tags=["Turni"])
def leggi_turni(
    punto: Optional[str] = Query(None, pattern=r"^PR\d{2}$"),
    settimana: Optional[date] = Query(None),
    db: Session = Depends(get_db)
):
    if punto:
        verifica_punto(db, punto)
    sett = risolvi_settimana(db, settimana)
    fine_sett = date.fromordinal(sett.toordinal() + 6)

    query_turni = """
        SELECT
            t.id AS turno_id,
            t.punto_id,
            t.data,
            t.fascia,
            to_char(t.ora_inizio, 'HH24:MI') AS ora_inizio,
            to_char(t.ora_fine, 'HH24:MI') AS ora_fine,
            a.id AS assegnazione_id,
            a.volontario_id,
            a.stato,
            a.ore_pianificate,
            rt.da_rinforzare,
            rt.probabilita AS probabilita_scoperto
        FROM solidale.turno t
        LEFT JOIN solidale.assegnazione a ON a.turno_id = t.id
        LEFT JOIN solidale.rischio_turno rt ON rt.turno_id = t.id
        WHERE t.data BETWEEN :inizio AND :fine
    """
    params = {"inizio": sett, "fine": fine_sett}
    if punto:
        query_turni += " AND t.punto_id = :punto"
        params["punto"] = punto

    query_turni += " ORDER BY t.data ASC, t.ora_inizio ASC, a.id ASC;"
    rows = db.execute(text(query_turni), params).mappings().all()

    turni_map = {}
    probabilita_per_punto = {}
    tot_assegnazioni = 0

    for row in rows:
        tid = row["turno_id"]
        if tid not in turni_map:
            probabilita = (
                round(float(row["probabilita_scoperto"]), 3)
                if row["probabilita_scoperto"] is not None
                else None
            )
            turni_map[tid] = {
                "turno_id": tid,
                "punto_id": row["punto_id"],
                "data": row["data"].isoformat(),
                "fascia": row["fascia"],
                "ora_inizio": row["ora_inizio"],
                "ora_fine": row["ora_fine"],
                "da_rinforzare": row["da_rinforzare"],
                "probabilita_scoperto": probabilita,
                "assegnazioni": []
            }
            if probabilita is not None:
                probabilita_per_punto.setdefault(row["punto_id"], []).append(probabilita)

        if row["assegnazione_id"]:
            tot_assegnazioni += 1
            turni_map[tid]["assegnazioni"].append({
                "assegnazione_id": row["assegnazione_id"],
                "volontario_id": row["volontario_id"],
                "nome": None,
                "stato": row["stato"],
                "ore_pianificate": round(float(row["ore_pianificate"]), 1)
            })

    lista_turni = list(turni_map.values())

    # Termometro del punto (contratto v0.2.2): probabilità MEDIA dei turni della settimana,
    # soglie lette dalla tabella parametro (0,25 e 0,35 scelte sul backtest; valori di riserva uguali).
    soglie = dict(db.execute(text("""
        SELECT chiave, valore FROM solidale.parametro
        WHERE chiave IN ('soglia_rischio_medio', 'soglia_rischio_alto');
    """)).all())
    soglia_media = float(soglie.get("soglia_rischio_medio", 0.25))
    soglia_alta = float(soglie.get("soglia_rischio_alto", 0.35))

    riepilogo_punti = []
    for punto_id in sorted({turno["punto_id"] for turno in lista_turni}):
        probabilita = probabilita_per_punto.get(punto_id, [])
        media = round(sum(probabilita) / len(probabilita), 3) if probabilita else None
        if media is None:
            termometro = None
        elif media >= soglia_alta:
            termometro = "alto"
        elif media >= soglia_media:
            termometro = "medio"
        else:
            termometro = "basso"
        riepilogo_punti.append({
            "punto_id": punto_id,
            "termometro": termometro,
            "probabilita_media": media
        })

    return {
        "settimana": sett.isoformat(),
        "riepilogo": {
            "turni": len(lista_turni),
            "assegnazioni": tot_assegnazioni,
            "punti": riepilogo_punti
        },
        "turni": lista_turni
    }


@api.get("/assegnazioni/{assegnazione_id}/sostituti", tags=["Turni"])
def leggi_sostituti(
    assegnazione_id: str,
    db: Session = Depends(get_db)
):
    ass = db.execute(text("""
        SELECT
            a.id AS assegnazione_id,
            a.volontario_id,
            t.id AS turno_id,
            t.punto_id,
            t.data,
            t.fascia,
            to_char(t.ora_inizio, 'HH24:MI') AS ora_inizio,
            to_char(t.ora_fine, 'HH24:MI') AS ora_fine
        FROM solidale.assegnazione a
        JOIN solidale.turno t ON t.id = a.turno_id
        WHERE a.id = :aid;
    """), {"aid": assegnazione_id}).mappings().first()

    if not ass:
        raise ApiError(404, "non_trovato", f"L'assegnazione {assegnazione_id} non esiste.")

    # W4-18: si scartano al momento della lettura i volontari che nel frattempo sono già in un turno
    # della stessa data e fascia (per esempio dopo un "Ci sono"); restano i primi 3, rinumerati.
    sostituti_raw = db.execute(text("""
        SELECT row_number() OVER (ORDER BY s.posizione) AS posizione, s.volontario_id, s.punteggio, s.motivi
        FROM solidale.sostituto_suggerito s
        WHERE s.assegnazione_id = :aid
          AND NOT EXISTS (
              SELECT 1 FROM solidale.assegnazione x JOIN solidale.turno tx ON tx.id = x.turno_id
              WHERE x.volontario_id = s.volontario_id AND x.stato <> 'scoperto'
                AND tx.data = :data AND tx.fascia = :fascia)
        ORDER BY s.posizione ASC
        LIMIT 3;
    """), {"aid": assegnazione_id, "data": ass["data"], "fascia": ass["fascia"]}).mappings().all()

    return {
        "assegnazione_id": ass["assegnazione_id"],
        "volontario_id": ass["volontario_id"],
        "turno": {
            "turno_id": ass["turno_id"],
            "punto_id": ass["punto_id"],
            "data": ass["data"].isoformat(),
            "fascia": ass["fascia"],
            "ora_inizio": ass["ora_inizio"],
            "ora_fine": ass["ora_fine"]
        },
        "sostituti": [
            {
                "posizione": s["posizione"],
                "volontario_id": s["volontario_id"],
                "nome": None,
                "punteggio": round(float(s["punteggio"]), 2),
                "motivi": s["motivi"] or []
            }
            for s in sostituti_raw
        ]
    }


@api.post("/assegnazioni/{assegnazione_id}/sostituzione", tags=["Turni"])
def registra_sostituzione(
    assegnazione_id: str,
    body: NuovaSostituzione,
    db: Session = Depends(get_db)
):
    ass = db.execute(text("""
        SELECT
            a.id, a.turno_id, a.volontario_id, a.stato, a.sostituto_id,
            a.ore_pianificate,
            t.data, t.fascia
        FROM solidale.assegnazione a
        JOIN solidale.turno t ON t.id = a.turno_id
        WHERE a.id = :aid;
    """), {"aid": assegnazione_id}).mappings().first()

    if not ass:
        raise ApiError(404, "non_trovato", f"L'assegnazione {assegnazione_id} non esiste.")

    if ass["stato"] == "sostituito" or ass["sostituto_id"] is not None:
        raise ApiError(
            409,
            "gia_sostituito",
            f"{assegnazione_id} è già stata sostituita da {ass['sostituto_id']}."
        )

    if body.sostituto_id == ass["volontario_id"]:
        raise ApiError(
            422,
            "sostituto_non_valido",
            "Il sostituto non può coincidere con il volontario già assegnato."
        )

    vol = db.execute(text("""
        SELECT attivo FROM solidale.volontario WHERE id = :vid;
    """), {"vid": body.sostituto_id}).mappings().first()

    if not vol or not vol["attivo"]:
        raise ApiError(
            422,
            "sostituto_non_valido",
            f"Il volontario {body.sostituto_id} non esiste o non è attivo."
        )

    impegnato = db.execute(text("""
        SELECT 1
        FROM solidale.assegnazione a2
        JOIN solidale.turno t2 ON t2.id = a2.turno_id
        WHERE t2.data = :data
          AND t2.fascia = :fascia
          AND (a2.volontario_id = :vid OR a2.sostituto_id = :vid);
    """), {"data": ass["data"], "fascia": ass["fascia"], "vid": body.sostituto_id}).scalar()

    if impegnato:
        raise ApiError(
            422,
            "sostituto_non_valido",
            f"{body.sostituto_id} è già assegnato a un turno nella stessa fascia."
        )

    db.execute(text("""
        UPDATE solidale.assegnazione
        SET stato = 'sostituito', sostituto_id = :vid
        WHERE id = :aid;
    """), {"vid": body.sostituto_id, "aid": assegnazione_id})
    db.commit()

    return {
        "assegnazione_id": ass["id"],
        "volontario_id": ass["volontario_id"],
        "nome": None,
        "stato": "sostituito",
        "sostituto_id": body.sostituto_id,
        "ore_pianificate": round(float(ass["ore_pianificate"]), 1)
    }


@api.get("/impatto", tags=["Impatto"], response_model=ImpattoResponse)
def leggi_impatto(
    da: str = Query("2025-09", pattern=r"^\d{4}-\d{2}$"),
    a: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
    punto: Optional[str] = Query(None, pattern=r"^PR\d{2}$"),
    db: Session = Depends(get_db)
):
    try:
        da_inizio = date.fromisoformat(f"{da}-01")
        a_inizio = date.fromisoformat(f"{a}-01") if a else None
    except ValueError as exc:
        raise ApiError(
            400,
            "parametro_non_valido",
            "I parametri da e a devono indicare mesi validi nel formato YYYY-MM."
        ) from exc

    if a_inizio is not None and a_inizio < da_inizio:
        raise ApiError(400, "parametro_non_valido", "Il mese a non può precedere il mese da.")

    if punto:
        verifica_punto(db, punto)

    return db.execute(text(SQL_IMPATTO), {
        "da": da,
        "a": a,
        "punto": punto,
    }).scalar_one()


SQL_IMPATTO = """
WITH input AS (
  SELECT to_date(coalesce(nullif(:da, ''), '2025-09'), 'YYYY-MM') AS da,
         to_date(nullif(:a, ''), 'YYYY-MM') AS a_input,
         nullif(:punto, '') AS punto
), par AS (
  SELECT i.da,
         coalesce(i.a_input,
                  greatest(i.da, coalesce((SELECT max(mese) FROM solidale.v_impatto_mensile), i.da))) AS a,
         i.punto,
         (SELECT valore FROM solidale.parametro WHERE chiave = 'kg_per_pasto') AS kg_per_pasto
  FROM input i
), mesi AS (
  SELECT generate_series(da, a, interval '1 month')::date AS mese FROM par
), imp AS (
  SELECT v.mese, sum(v.kg_recuperati) AS kg_recuperati, sum(v.kg_distribuiti) AS kg_distribuiti,
         sum(v.kg_scartati) AS kg_scartati, sum(v.pasti_equivalenti) AS pasti
  FROM solidale.v_impatto_mensile v CROSS JOIN par p
  WHERE v.mese BETWEEN p.da AND p.a
    AND (p.punto IS NULL OR v.punto_id = p.punto)
  GROUP BY v.mese
), tur AS (
  SELECT date_trunc('month', t.data)::date AS mese,
         count(*) AS assegnazioni,
         count(*) FILTER (WHERE a.stato = 'scoperto') AS scoperte,
         coalesce(sum(a.ore_effettive), 0) AS ore
  FROM solidale.assegnazione a
  JOIN solidale.turno t ON t.id = a.turno_id
  CROSS JOIN par p
  WHERE t.data >= p.da
    AND t.data < (p.a + interval '1 month')
    AND (p.punto IS NULL OR t.punto_id = p.punto)
  GROUP BY 1
), serie AS (
  SELECT m.mese,
         coalesce(i.kg_recuperati, 0) AS kg_recuperati,
         coalesce(i.kg_distribuiti, 0) AS kg_distribuiti,
         coalesce(i.kg_scartati, 0) AS kg_scartati,
         coalesce(i.pasti, 0) AS pasti,
         coalesce(tu.ore, 0) AS ore,
         coalesce(tu.assegnazioni, 0) AS assegnazioni,
         coalesce(tu.scoperte, 0) AS scoperte
  FROM mesi m
  LEFT JOIN imp i USING (mese)
  LEFT JOIN tur tu USING (mese)
), ben AS (
  SELECT count(*) AS nuclei, coalesce(sum(n_componenti), 0) AS persone, coalesce(sum(n_minori), 0) AS minori
  FROM solidale.beneficiario b CROSS JOIN par p
  WHERE b.stato_scheda = 'attiva' AND (p.punto IS NULL OR b.punto_riferimento_id = p.punto)
), vol AS (
  SELECT count(DISTINCT CASE WHEN a.stato = 'sostituito' THEN a.sostituto_id ELSE a.volontario_id END)
           FILTER (WHERE a.stato IN ('coperto','sostituito')) AS volontari_attivi,
         count(*) FILTER (WHERE a.stato IN ('coperto','sostituito')) AS turni_coperti,
         coalesce(sum(a.ore_effettive), 0) AS ore,
         count(*) FILTER (WHERE a.stato = 'sostituito') AS sostituzioni
  FROM solidale.assegnazione a
  JOIN solidale.turno t ON t.id = a.turno_id
  CROSS JOIN par p
  WHERE t.data >= p.da AND t.data < (p.a + interval '1 month')
    AND (p.punto IS NULL OR t.punto_id = p.punto)
), salva AS (
  SELECT count(*) AS suggeriti,
         count(*) FILTER (WHERE ts.stato = 'fatto') AS fatti,
         coalesce(sum(ts.kg) FILTER (WHERE ts.stato = 'fatto'), 0) AS kg_fatti
  FROM solidale.trasferimento_suggerito ts CROSS JOIN par p
  WHERE ts.settimana >= p.da AND ts.settimana < (p.a + interval '1 month')
    AND (p.punto IS NULL OR ts.da_punto_id = p.punto)
), voce AS (
  SELECT m.*, to_char(m.ricevuto_il, 'YYYY-MM') AS mese
  FROM solidale.messaggio m CROSS JOIN par p
  WHERE m.fonte IN ('recensione', 'feedback_app') AND m.autore_ruolo = 'beneficiario'
    AND m.ricevuto_il >= (p.da::timestamp AT TIME ZONE 'Europe/Rome')
    AND m.ricevuto_il < ((p.a + interval '1 month')::timestamp AT TIME ZONE 'Europe/Rome')
    AND (p.punto IS NULL OR m.punto_id = p.punto)
)
SELECT json_build_object(
  'periodo', (SELECT json_build_object('da', to_char(da, 'YYYY-MM'), 'a', to_char(a, 'YYYY-MM')) FROM par),
  'punto_id', (SELECT punto FROM par),
  'totali', (SELECT json_build_object(
      'kg_recuperati', round(sum(kg_recuperati), 1),
      'kg_distribuiti_stimati', round(sum(kg_distribuiti), 1),
      'kg_scartati', round(sum(kg_scartati), 1),
      'tasso_spreco', round(sum(kg_scartati) / nullif(sum(kg_recuperati), 0), 3),
      'pasti_equivalenti', sum(pasti)::int,
      'ore_volontariato', round(sum(ore), 1),
      'tasso_scopertura_turni', round(sum(scoperte)::numeric / nullif(sum(assegnazioni), 0), 3),
      'nuclei_attivi', (SELECT nuclei FROM ben),
      'persone_raggiunte', (SELECT persone FROM ben),
      'minori_raggiunti', (SELECT minori FROM ben)) FROM serie),
  'mensile', coalesce((SELECT json_agg(json_build_object(
      'mese', to_char(mese, 'YYYY-MM'),
      'kg_recuperati', round(kg_recuperati, 1), 'kg_distribuiti_stimati', round(kg_distribuiti, 1),
      'kg_scartati', round(kg_scartati, 1), 'pasti_equivalenti', pasti::int,
      'ore_volontariato', round(ore, 1),
      'tasso_scopertura_turni', round(scoperte::numeric / nullif(assegnazioni, 0), 3)) ORDER BY mese)
    FROM serie), '[]'::json),
  'volontari', (SELECT json_build_object(
      'volontari_attivi', volontari_attivi, 'turni_coperti', turni_coperti,
      'ore_volontariato', round(ore, 1), 'sostituzioni', sostituzioni) FROM vol),
  'salva_scadenze', (SELECT json_build_object(
      'trasferimenti_suggeriti', suggeriti, 'trasferimenti_fatti', fatti,
      'kg_trasferiti', round(kg_fatti, 1),
      'riduzione_spreco_stimata', (SELECT valore FROM solidale.parametro WHERE chiave = 'riduzione_spreco_stimata'))
    FROM salva),
  'voce_beneficiari', json_build_object(
      'n_messaggi', (SELECT count(*) FROM voce),
      'voto_medio', (SELECT round(avg(voto), 1) FROM voce),
      'sentiment', (SELECT json_build_object(
          'negativo', count(*) FILTER (WHERE sentiment = 'negativo'),
          'neutro', count(*) FILTER (WHERE sentiment = 'neutro'),
          'positivo', count(*) FILTER (WHERE sentiment = 'positivo')) FROM voce),
      'citazioni', coalesce((SELECT json_agg(json_build_object(
          'mese', mese, 'punto_id', punto_id, 'voto', voto, 'testo_anonimizzato', testo_anonimizzato))
        FROM (SELECT * FROM voce WHERE sentiment = 'positivo'
              ORDER BY sentiment_punteggio DESC NULLS LAST, ricevuto_il DESC LIMIT 3) c), '[]'::json)),
  'ipotesi', json_build_object(
      'kg_per_pasto', (SELECT kg_per_pasto FROM par),
      'note', json_build_array(
        'Le distribuzioni sono stimate con il bilancio di magazzino (giacenza iniziale + donato − scartato − giacenza finale).',
        'Gli scarti sono una stima minima: alcuni punti li registrano meno degli altri.',
        'I pezzi sono convertiti in kg con un peso medio per categoria.',
        'riduzione_spreco_stimata viene dalla simulazione lug-ott 2026 del Salva-scadenze (ipotesi ottimistica), non da una misura.'))
) AS risposta;
"""


@api.get("/messaggi", tags=["Messaggi"])
def leggi_messaggi(
    categoria: Optional[str] = Query(None),
    fonte: Optional[str] = Query(None),
    punto: Optional[str] = Query(None, pattern=r"^PR\d{2}$"),
    da: Optional[date] = Query(None),
    a: Optional[date] = Query(None),
    pagina: int = Query(1, ge=1),
    per_pagina: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db)
):
    if punto:
        verifica_punto(db, punto)

    where_base = ["fonte != 'nota_operatore'"]
    params = {}

    if punto:
        where_base.append("punto_id = :punto")
        params["punto"] = punto
    if da:
        where_base.append("ricevuto_il::date >= :da")
        params["da"] = da
    if a:
        where_base.append("ricevuto_il::date <= :a")
        params["a"] = a

    base_sql = " AND ".join(where_base)

    conteggi = db.execute(text(f"""
        SELECT categoria_predetta AS categoria, COUNT(*) AS n
        FROM solidale.messaggio
        WHERE {base_sql} AND categoria_predetta IS NOT NULL
        GROUP BY categoria_predetta
        ORDER BY n DESC;
    """), params).mappings().all()

    sodd_where = ["fonte IN ('recensione', 'feedback_app')"]
    if punto:
        sodd_where.append("punto_id = :punto")
    if da:
        sodd_where.append("ricevuto_il::date >= :da")
    if a:
        sodd_where.append("ricevuto_il::date <= :a")
    sodd_sql = " AND ".join(sodd_where)

    sodd_tot = db.execute(text(f"""
        SELECT
            ROUND(AVG(voto)::numeric, 1) AS voto_medio,
            COUNT(voto) AS n_voti,
            COUNT(*) FILTER (WHERE sentiment = 'negativo') AS neg,
            COUNT(*) FILTER (WHERE sentiment = 'neutro') AS neu,
            COUNT(*) FILTER (WHERE sentiment = 'positivo') AS pos
        FROM solidale.messaggio
        WHERE {sodd_sql};
    """), params).mappings().first()

    sodd_mensile = db.execute(text(f"""
        SELECT
            to_char(ricevuto_il, 'YYYY-MM') AS mese,
            ROUND(AVG(voto)::numeric, 1) AS voto_medio,
            COUNT(voto) AS n_voti
        FROM solidale.messaggio
        WHERE {sodd_sql} AND voto IS NOT NULL
        GROUP BY to_char(ricevuto_il, 'YYYY-MM')
        ORDER BY mese ASC;
    """), params).mappings().all()

    where_lista = list(where_base)
    if categoria:
        where_lista.append("categoria_predetta = :categoria")
        params["categoria"] = categoria
    if fonte:
        where_lista.append("fonte = :fonte")
        params["fonte"] = fonte

    lista_sql = " AND ".join(where_lista)
    totale = db.execute(text(f"SELECT COUNT(*) FROM solidale.messaggio WHERE {lista_sql};"), params).scalar() or 0

    params["limit"] = per_pagina
    params["offset"] = (pagina - 1) * per_pagina

    rows = db.execute(text(f"""
        SELECT
            id, fonte, ricevuto_il, autore_ruolo, punto_id, voto,
            oggetto, testo_anonimizzato, categoria_predetta, confidenza,
            sentiment, sentiment_punteggio, entita_estratte
        FROM solidale.messaggio
        WHERE {lista_sql}
        ORDER BY ricevuto_il DESC
        LIMIT :limit OFFSET :offset;
    """), params).mappings().all()

    messaggi = []
    for r in rows:
        item = dict(r)
        if item["ricevuto_il"]:
            item["ricevuto_il"] = item["ricevuto_il"].isoformat()
        messaggi.append(item)

    return {
        "totale": totale,
        "pagina": pagina,
        "per_pagina": per_pagina,
        "conteggi_per_categoria": [dict(c) for c in conteggi],
        "soddisfazione": {
            "voto_medio": float(sodd_tot["voto_medio"]) if sodd_tot and sodd_tot["voto_medio"] is not None else None,
            "n_voti": int(sodd_tot["n_voti"]) if sodd_tot else 0,
            "sentiment": {
                "negativo": int(sodd_tot["neg"]) if sodd_tot else 0,
                "neutro": int(sodd_tot["neu"]) if sodd_tot else 0,
                "positivo": int(sodd_tot["pos"]) if sodd_tot else 0
            },
            "mensile": [
                {
                    "mese": m["mese"],
                    "voto_medio": float(m["voto_medio"]),
                    "n_voti": int(m["n_voti"])
                }
                for m in sodd_mensile
            ]
        },
        "messaggi": messaggi
    }


@api.post("/feedback", status_code=201, tags=["Messaggi"])
def invia_feedback(
    body: NuovoFeedback,
    db: Session = Depends(get_db)
):
    if body.punto_id:
        esiste = db.execute(
            text("SELECT 1 FROM solidale.punto_ritiro WHERE id = :p;"),
            {"p": body.punto_id}
        ).scalar()
        if not esiste:
            raise ApiError(422, "dati_non_validi", f"Il punto {body.punto_id} non esiste.")

    testo_pulito = anonimizza_testo(body.commento)
    ora_ricezione = datetime.now(timezone.utc).astimezone()

    new_id = db.execute(text("""
        INSERT INTO solidale.messaggio (
            fonte, ricevuto_il, autore_ruolo, punto_id, voto, testo_anonimizzato
        )
        VALUES (
            'feedback_app', :ricevuto_il, :ruolo, :punto, :voto, :testo
        )
        RETURNING id;
    """), {
        "ricevuto_il": ora_ricezione,
        "ruolo": body.ruolo_autore,
        "punto": body.punto_id,
        "voto": body.voto,
        "testo": testo_pulito
    }).scalar()
    db.commit()

    return {
        "id": new_id,
        "ricevuto_il": ora_ricezione.isoformat()
    }


@api.get("/segnalazioni", tags=["Segnalazioni"])
def api_leggi_segnalazioni(
    stato: Optional[Literal["aperta", "in_gestione", "chiusa"]] = None,
    limite: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    try:
        return leggi_segnalazioni_db(db, stato, limite)
    except ErroreLetturaDati as exc:
        raise ApiError(500, "errore_database", str(exc)) from exc


@api.post("/segnalazioni", status_code=201, tags=["Segnalazioni"])
def api_inserisci_segnalazione(
    body: NuovaSegnalazione,
    db: Session = Depends(get_db),
):
    body = body.model_copy(
        update={"testo_anonimizzato": anonimizza_testo(body.testo_anonimizzato)}
    )
    try:
        return {"id": inserisci_segnalazione(db, body)}
    except ErroreScritturaDati as exc:
        raise ApiError(500, "errore_database", str(exc)) from exc


@api.patch("/segnalazioni/{segnalazione_id}", tags=["Segnalazioni"])
def api_aggiorna_segnalazione(
    segnalazione_id: int = PathParameter(..., gt=0),
    body: AggiornamentoStatoSegnalazione = ...,
    db: Session = Depends(get_db),
):
    try:
        return aggiorna_stato_segnalazione(db, segnalazione_id, body)
    except LookupError as exc:
        raise ApiError(404, "non_trovato", str(exc)) from exc
    except ErroreScritturaDati as exc:
        raise ApiError(500, "errore_database", str(exc)) from exc


# POST /api/donazioni è in server/area_utenti.py (contratto v0.2.3), con GET e PATCH e il ruolo donatore.


def calcola_kg(db: Session, categoria_id: int, quantita: Decimal, unita: str) -> Decimal:
    categoria = db.execute(text("""
        SELECT peso_medio_pz_kg
        FROM solidale.categoria_prodotto
        WHERE id = :categoria_id;
    """), {"categoria_id": categoria_id}).mappings().first()
    if not categoria:
        raise ApiError(422, "dati_non_validi", f"La categoria {categoria_id} non esiste.")

    if unita == "kg":
        kg = quantita
    else:
        peso_medio = categoria["peso_medio_pz_kg"]
        if peso_medio is None:
            raise ApiError(
                422,
                "dati_non_validi",
                f"La categoria {categoria_id} non ha un peso medio per la conversione da pezzi."
            )
        kg = quantita * Decimal(peso_medio)

    kg = kg.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if kg <= 0:
        raise ApiError(422, "dati_non_validi", "La quantità convertita in kg deve essere maggiore di zero.")
    return kg


def normalizza_quantita(quantita: Decimal) -> Decimal:
    normalizzata = quantita.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if normalizzata <= 0:
        raise ApiError(422, "dati_non_validi", "La quantità deve essere maggiore di zero dopo l'arrotondamento.")
    return normalizzata


@api.post(
    "/giacenze",
    status_code=201,
    response_model=GiacenzaRegistrata,
    responses={
        400: {"model": RispostaErroreApi, "description": "Data di rilevazione non valida"},
        422: {"model": RispostaErroreApi, "description": "Dati non validi"},
    },
    tags=["Giacenze e scarti"]
)
def crea_giacenza(
    body: NuovaGiacenza,
    db: Session = Depends(get_db)
):
    if body.data_rilevazione.weekday() != 0:
        raise ApiError(400, "parametro_non_valido", "data_rilevazione deve essere un lunedì.")

    punto_ok = db.execute(
        text("SELECT 1 FROM solidale.punto_ritiro WHERE id = :punto;"),
        {"punto": body.punto}
    ).scalar()
    if not punto_ok:
        raise ApiError(422, "dati_non_validi", f"Il punto {body.punto} non esiste.")

    quantita = normalizza_quantita(body.quantita)
    kg = calcola_kg(db, body.categoria_id, quantita, body.unita)
    db.execute(text("""
        INSERT INTO solidale.giacenza (
            data_rilevazione, punto_id, categoria_id, quantita, unita, kg, scadenza_piu_vicina
        )
        VALUES (
            :data_rilevazione, :punto, :categoria_id, :quantita, :unita, :kg, :scadenza_piu_vicina
        )
        ON CONFLICT (data_rilevazione, punto_id, categoria_id) DO UPDATE SET
            quantita = EXCLUDED.quantita,
            unita = EXCLUDED.unita,
            kg = EXCLUDED.kg,
            scadenza_piu_vicina = EXCLUDED.scadenza_piu_vicina;
    """), {
        "data_rilevazione": body.data_rilevazione,
        "punto": body.punto,
        "categoria_id": body.categoria_id,
        "quantita": quantita,
        "unita": body.unita,
        "kg": kg,
        "scadenza_piu_vicina": body.scadenza_piu_vicina
    })
    db.commit()

    return {
        "data_rilevazione": body.data_rilevazione.isoformat(),
        "punto": body.punto,
        "categoria_id": body.categoria_id,
        "quantita": float(quantita),
        "unita": body.unita,
        "kg": float(kg),
        "kg_stimato": body.unita == "pz",
        "scadenza_piu_vicina": (
            body.scadenza_piu_vicina.isoformat() if body.scadenza_piu_vicina else None
        )
    }


@api.post(
    "/scarti",
    status_code=201,
    response_model=ScartoRegistrato,
    responses={
        400: {"model": RispostaErroreApi, "description": "Richiesta non elaborabile"},
        422: {"model": RispostaErroreApi, "description": "Dati non validi"},
    },
    tags=["Giacenze e scarti"]
)
def crea_scarto(
    body: NuovoScarto,
    db: Session = Depends(get_db)
):
    if not body.prodotto.strip():
        raise ApiError(422, "dati_non_validi", "Il prodotto non può essere vuoto.")

    punto_ok = db.execute(
        text("SELECT 1 FROM solidale.punto_ritiro WHERE id = :punto;"),
        {"punto": body.punto}
    ).scalar()
    if not punto_ok:
        raise ApiError(422, "dati_non_validi", f"Il punto {body.punto} non esiste.")

    operatore_ok = db.execute(text("""
        SELECT 1
        FROM riservato.utente u
        JOIN solidale.operatore o ON o.id = u.soggetto_id
        WHERE u.soggetto_id = :operatore
          AND u.ruolo IN ('operatore', 'admin')
          AND u.attivo = true;
    """), {"operatore": body.operatore}).scalar()
    if not operatore_ok:
        raise ApiError(
            422,
            "dati_non_validi",
            f"L'operatore {body.operatore} non esiste, non è attivo o non ha un ruolo abilitato."
        )

    quantita = normalizza_quantita(body.quantita)
    kg = calcola_kg(db, body.categoria_id, quantita, body.unita)
    new_id = db.execute(text("""
        INSERT INTO solidale.scarto (
            data, punto_id, categoria_id, prodotto_originale,
            quantita, unita, kg, causale, causale_originale, operatore_id
        )
        VALUES (
            :data, :punto, :categoria_id, :prodotto,
            :quantita, :unita, :kg, :causale, :causale_originale, :operatore
        )
        RETURNING id;
    """), {
        "data": body.data,
        "punto": body.punto,
        "categoria_id": body.categoria_id,
        "prodotto": body.prodotto.strip(),
        "quantita": quantita,
        "unita": body.unita,
        "kg": kg,
        "causale": body.causale,
        "causale_originale": body.causale,
        "operatore": body.operatore
    }).scalar()
    db.commit()

    return {
        "id": new_id,
        "data": body.data.isoformat(),
        "punto": body.punto,
        "categoria_id": body.categoria_id,
        "prodotto": body.prodotto.strip(),
        "quantita": float(quantita),
        "unita": body.unita,
        "kg": float(kg),
        "kg_stimato": body.unita == "pz",
        "causale": body.causale,
        "operatore": body.operatore
    }