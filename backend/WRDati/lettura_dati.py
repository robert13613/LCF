from datetime import date
from typing import Optional

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


class ErroreLetturaDati(RuntimeError):
    """Errore durante il recupero dei dati applicativi."""


def _interroga(sessione: Session, descrizione: str, query: str, parametri=None):
    try:
        return sessione.execute(text(query), parametri or {})
    except SQLAlchemyError as exc:
        sessione.rollback()
        raise ErroreLetturaDati(
            f"Errore durante la lettura di {descrizione} dal database."
        ) from exc


def risolvi_settimana(sessione: Session, settimana: Optional[date] = None) -> date:
    if settimana is not None:
        if settimana.weekday() != 0:
            raise ValueError("La data della settimana deve essere un lunedì.")
        return settimana

    ultima = _interroga(
        sessione,
        "la settimana più recente",
        """
        SELECT MAX(data_rilevazione)
        FROM solidale.giacenza
        WHERE EXTRACT(ISODOW FROM data_rilevazione) = 1;
        """,
    ).scalar()
    oggi = date.today()
    return ultima or date.fromordinal(oggi.toordinal() - oggi.weekday())


def leggi_anagrafiche(sessione: Session) -> dict:
    punti = _interroga(
        sessione,
        "i punti di ritiro",
        """
        SELECT id, nome, comune, frigorifero, capienza_kg
        FROM solidale.punto_ritiro
        ORDER BY id;
        """,
    ).mappings().all()
    categorie = _interroga(
        sessione,
        "le categorie prodotto",
        """
        SELECT id, nome, macro, unita_standard, peso_medio_pz_kg,
               deperibile, richiede_frigo
        FROM solidale.categoria_prodotto
        ORDER BY id;
        """,
    ).mappings().all()
    settimane = _interroga(
        sessione,
        "le settimane disponibili",
        """
        SELECT MIN(data_rilevazione) AS prima, MAX(data_rilevazione) AS ultima
        FROM solidale.giacenza
        WHERE EXTRACT(ISODOW FROM data_rilevazione) = 1;
        """,
    ).mappings().first()

    return {
        "punti": [dict(punto) for punto in punti],
        "categorie": [dict(categoria) for categoria in categorie],
        "settimane": {
            "prima": settimane["prima"] if settimane else None,
            "ultima": settimane["ultima"] if settimane else None,
        },
    }


def leggi_turni(
    sessione: Session,
    punto: Optional[str] = None,
    settimana: Optional[date] = None,
) -> dict:
    inizio = risolvi_settimana(sessione, settimana)
    fine = date.fromordinal(inizio.toordinal() + 6)
    parametri = {"inizio": inizio, "fine": fine}
    filtro_punto = ""
    if punto:
        filtro_punto = "AND t.punto_id = :punto"
        parametri["punto"] = punto

    righe = _interroga(
        sessione,
        "i turni",
        f"""
        SELECT
            t.id AS turno_id, t.punto_id, t.data, t.fascia,
            to_char(t.ora_inizio, 'HH24:MI') AS ora_inizio,
            to_char(t.ora_fine, 'HH24:MI') AS ora_fine,
            a.id AS assegnazione_id, a.volontario_id, a.stato,
            a.ore_pianificate
        FROM solidale.turno t
        LEFT JOIN solidale.assegnazione a ON a.turno_id = t.id
        WHERE t.data BETWEEN :inizio AND :fine {filtro_punto}
        ORDER BY t.data, t.ora_inizio, a.id;
        """,
        parametri,
    ).mappings().all()

    turni = {}
    for riga in righe:
        turno = turni.setdefault(
            riga["turno_id"],
            {
                "turno_id": riga["turno_id"],
                "punto_id": riga["punto_id"],
                "data": riga["data"],
                "fascia": riga["fascia"],
                "ora_inizio": riga["ora_inizio"],
                "ora_fine": riga["ora_fine"],
                "assegnazioni": [],
            },
        )
        if riga["assegnazione_id"] is not None:
            turno["assegnazioni"].append(
                {
                    "assegnazione_id": riga["assegnazione_id"],
                    "volontario_id": riga["volontario_id"],
                    "stato": riga["stato"],
                    "ore_pianificate": riga["ore_pianificate"],
                }
            )

    return {"settimana": inizio, "turni": list(turni.values())}


def leggi_scadenze(
    sessione: Session,
    punto: str,
    settimana: Optional[date] = None,
) -> dict:
    inizio = risolvi_settimana(sessione, settimana)
    righe = _interroga(
        sessione,
        "le scadenze",
        """
        SELECT
            g.categoria_id, c.nome AS categoria, g.kg,
            g.scadenza_piu_vicina,
            (g.scadenza_piu_vicina - :settimana) AS giorni_alla_scadenza,
            c.richiede_frigo
        FROM solidale.giacenza g
        JOIN solidale.categoria_prodotto c ON c.id = g.categoria_id
        WHERE g.punto_id = :punto
          AND g.data_rilevazione = :settimana
          AND g.kg > 0
        ORDER BY (g.scadenza_piu_vicina - :settimana) ASC NULLS LAST;
        """,
        {"punto": punto, "settimana": inizio},
    ).mappings().all()

    return {
        "punto_id": punto,
        "settimana": inizio,
        "righe": [
            {
                **dict(riga),
                "urgenza": (
                    "nessuna"
                    if riga["giorni_alla_scadenza"] is None
                    else "scaduta"
                    if riga["giorni_alla_scadenza"] < 0
                    else "alta"
                    if riga["giorni_alla_scadenza"] <= 2
                    else "media"
                    if riga["giorni_alla_scadenza"] <= 7
                    else "bassa"
                ),
            }
            for riga in righe
        ],
    }


def leggi_feedback(
    sessione: Session,
    feedback_id: Optional[int] = None,
    limite: int = 50,
) -> list[dict]:
    filtro_id = ""
    parametri = {"limite": limite}
    if feedback_id is not None:
        filtro_id = "AND id = :feedback_id"
        parametri["feedback_id"] = feedback_id

    righe = _interroga(
        sessione,
        "i feedback",
        f"""
        SELECT id, ricevuto_il, autore_ruolo, punto_id, voto,
               testo_anonimizzato
        FROM solidale.messaggio
        WHERE fonte = 'feedback_app' {filtro_id}
        ORDER BY ricevuto_il DESC
        LIMIT :limite;
        """,
        parametri,
    ).mappings().all()
    return [dict(riga) for riga in righe]


def leggi_segnalazioni(
    sessione: Session,
    stato: Optional[str] = None,
    limite: int = 50,
) -> list[dict]:
    filtro_stato = ""
    parametri = {"limite": limite}
    if stato:
        filtro_stato = "AND stato = :stato"
        parametri["stato"] = stato

    righe = _interroga(
        sessione,
        "le segnalazioni",
        f"""
        SELECT id, origine, messaggio_id, autore_ruolo, creata_il,
               categoria, priorita, stato, chiusa_il, testo_anonimizzato,
               donazione_id, punto_id, turno_id
        FROM solidale.segnalazione
        WHERE true {filtro_stato}
        ORDER BY creata_il DESC
        LIMIT :limite;
        """,
        parametri,
    ).mappings().all()
    return [dict(riga) for riga in righe]
