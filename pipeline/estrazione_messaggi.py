import re
from datetime import datetime
import pandas as pd
from docx import Document
from sqlalchemy import text
from flow import get_db_engine


RE_EMAIL_HDR = re.compile(r"^EMAIL\s+\d+$", re.IGNORECASE)
RE_CHAT = re.compile(r"^\[(\d{2}/\d{2}/\d{4})\s+(\d{2}:\d{2})\]\s+([^:]+):\s*(.+)$")
RE_NOTA = re.compile(r"^(\d{2}/\d{2}/\d{4})\s+-\s+(OP\d+)\s+-\s+(B\d+):\s*(.+)$")
RE_REC = re.compile(
    r"^(.+?)\s*\(([^)]+)\)\s*-\s*(\d)/5\s*-\s*(\d{2}/\d{2}/\d{4})(.*)$"
)

# Anonimizzazione PII (codici fiscali, email, telefoni, nomi di persona)
RE_CF = re.compile(r"\b[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]\b", re.IGNORECASE)
RE_MAIL = re.compile(r"\b[\w\.-]+@[\w\.-]+\.\w+\b")
RE_TEL = re.compile(r"\b(?:0\d{1,3}|3\d{2})[\s\.-]?\d{3}[\s\.-]?\d{3,4}\b")

NOMI_PERSONA = [
    "Marta Ferraro", "Sandro Beltrame", "Elena Rossetti", "don Luca",
    "Giorgio Marchetti", "Laura Bruno", "Prof.ssa Anna Colombo", "Anna Colombo",
    "Davide Ottone", "Chiara Gallo", "Paolo Ferraris", "Franca",
    "Marisa Cattaneo", "Simone Greco", "Andrea Pellegrino", "Luisa Barbero",
    "Dott. Massimo Riva", "Massimo Riva", "Famiglia Occelli", "Roberto Fiorio",
    "Federica Aimone", "Federica", "Giulia", "Stefano Gamba", "Peter Lang",
    "Maria Teresa Bosio", "Daniele Costa", "Paola Neri", "Gianfranco Ruffino",
    "Gianfranco", "Walter Sartori", "Paolo", "Rosa", "Enrico", "Silvia",
    "Davide", "Lucia", "Franco", "Elena", "Tommaso", "Chiara", "Gianni", "Sofia",
    "Daniele", "Andrea",
]


def anonimizza_testo(testo: str) -> str:
    t = RE_CF.sub("[CODICE_FISCALE]", testo)
    t = RE_MAIL.sub("[EMAIL]", t)
    t = RE_TEL.sub("[TELEFONO]", t)
    for nome in sorted(NOMI_PERSONA, key=len, reverse=True):
        t = re.sub(rf"\b{re.escape(nome)}\b", "[PERSONA]", t)
    return t.strip()


def classifica_ruolo_email(mittente: str) -> str:
    m = mittente.lower()
    if "comune di" in m or "assessorato" in m or "istituto comprensivo" in m:
        return "ente_pubblico"
    if any(k in m for k in ["cooperativa", "parrocchia", "banco alimentare", "associazione", "fondazione", "coldiretti"]):
        return "partner"
    if "punto chieri" in m or "responsabile" in m:
        return "operatore"
    if "magazzino pro" in m:
        return "altro"
    return "donatore"


def classifica_ruolo_recensione(etichetta: str) -> str:
    e = etichetta.lower().strip()
    if "donat" in e:
        return "donatore"
    if "volontar" in e:
        return "volontario"
    if "visitat" in e:
        return "visitatore"
    return "altro"


def parse_data(d_str: str, ora_str: str = "12:00") -> str:
    dt = datetime.strptime(f"{d_str.strip()} {ora_str.strip()}", "%d/%m/%Y %H:%M")
    return dt.strftime("%Y-%m-%d %H:%M:%S+01:00")


def estrai_messaggi_df(docx_path: str = "comunicazioni_e_note.docx") -> pd.DataFrame:
    doc = Document(docx_path)
    righe = []
    email_curr = None
    corpo_email = []

    def chiudi_email():
        if email_curr is not None:
            testo_raw = "\n".join(corpo_email).strip()
            righe.append({
                "fonte": "email",
                "ricevuto_il": email_curr["ricevuto_il"],
                "autore_ruolo": email_curr["autore_ruolo"],
                "operatore_id": None,
                "beneficiario_id": None,
                "voto": None,
                "oggetto": anonimizza_testo(email_curr.get("oggetto", "")),
                "testo_anonimizzato": anonimizza_testo(testo_raw),
            })

    for p in doc.paragraphs:
        txt = p.text.strip()
        if not txt:
            continue

        if RE_EMAIL_HDR.match(txt):
            chiudi_email()
            email_curr = {}
            corpo_email = []
            continue

        if email_curr is not None:
            if re.match(r"^\d+\.\s+", txt):
                chiudi_email()
                email_curr = None
                corpo_email = []
            elif not corpo_email and txt.lower().startswith("data:"):
                email_curr["ricevuto_il"] = parse_data(txt.split(":", 1)[1])
                continue
            elif not corpo_email and txt.lower().startswith("da:"):
                email_curr["autore_ruolo"] = classifica_ruolo_email(txt.split(":", 1)[1])
                continue
            elif not corpo_email and txt.lower().startswith("oggetto:"):
                email_curr["oggetto"] = txt.split(":", 1)[1].strip()
                continue
            else:
                corpo_email.append(txt)
                continue

        m_chat = RE_CHAT.match(txt)
        if m_chat:
            d_s, o_s, _, msg_s = m_chat.groups()
            righe.append({
                "fonte": "chat_volontari",
                "ricevuto_il": parse_data(d_s, o_s),
                "autore_ruolo": "volontario",
                "operatore_id": None,
                "beneficiario_id": None,
                "voto": None,
                "oggetto": None,
                "testo_anonimizzato": anonimizza_testo(msg_s),
            })
            continue

        m_nota = RE_NOTA.match(txt)
        if m_nota:
            d_s, op_id, ben_id, nota_s = m_nota.groups()
            righe.append({
                "fonte": "nota_operatore",
                "ricevuto_il": parse_data(d_s, "12:00"),
                "autore_ruolo": "operatore",
                "operatore_id": op_id.strip(),
                "beneficiario_id": ben_id.strip(),
                "voto": None,
                "oggetto": None,
                "testo_anonimizzato": anonimizza_testo(nota_s),
            })
            continue

        m_rec = RE_REC.match(txt)
        if m_rec:
            _, ruolo_s, voto_s, d_s, resto_s = m_rec.groups()
            righe.append({
                "fonte": "recensione",
                "ricevuto_il": parse_data(d_s, "12:00"),
                "autore_ruolo": classifica_ruolo_recensione(ruolo_s),
                "operatore_id": None,
                "beneficiario_id": None,
                "voto": int(voto_s),
                "oggetto": None,
                "testo_anonimizzato": anonimizza_testo(resto_s.strip()),
            })
            continue

    chiudi_email()
    df = pd.DataFrame(righe)
    df.to_csv("messaggi_anonimizzati.csv", index=False, encoding="utf-8")
    return df


if __name__ == "__main__":
    df_msg = estrai_messaggi_df("comunicazioni_e_note.docx")
    print(f"Estratti {len(df_msg)} messaggi anonimizzati:")
    print(df_msg["fonte"].value_counts().to_dict())

    engine = get_db_engine()
    with engine.begin() as conn:
        df_msg.to_sql(
            "messaggio",
            conn,
            schema="solidale",
            if_exists="append",
            index=False,
            method="multi",
            chunksize=200,
        )
        tot = conn.execute(text("SELECT COUNT(*) FROM solidale.messaggio")).scalar()
    print(f"[OK] solidale.messaggio: {tot} righe totali caricate su Supabase!")