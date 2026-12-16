from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import math
import os
from pathlib import Path
import re
from typing import Any

from classifier import MessageClassifierService
from train_classifier import anonymize_text

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_WEIGHTS = BASE_DIR / "classifier_weights.joblib"
DEFAULT_DOCX = BASE_DIR / "comunicazioni_e_note_storico_4_anni.docx"

# Mappa dei 7 punti di ritiro presenti in solidale.punto_ritiro
PUNTI_MAP: dict[str, str] = {
    "barriera": "PR01",
    "mirafiori": "PR02",
    "moncalieri": "PR03",
    "collegno": "PR04",
    "chieri": "PR05",
    "nichelino": "PR06",
    "venaria": "PR07",
}

VALID_OPERATORS: set[str] = {"OP01", "OP02", "OP03", "OP04", "OP05", "OP06"}

# Motore lessicale + bigrammi calibrato con sentiment_punteggio in [-1, +1]
PAROLE_POS: set[str] = {
    "ottimo", "ottima", "ottimi", "ottime", "eccellente", "eccellenti",
    "perfetto", "perfetta", "perfetti", "perfette", "grazie",
    "veloce", "veloci", "rapido", "rapida", "rapidi", "rapide",
    "gentile", "gentili", "gentilissimo", "gentilissima", "gentilissimi", "gentilissime",
    "disponibile", "disponibili", "disponibilissimo", "disponibilissimi",
    "risolto", "risolta", "risolti", "risolte", "soddisfatto", "soddisfatta", "soddisfatti", "soddisfatte",
    "consiglio", "consigliato", "consigliata", "consigliatissimo",
    "efficiente", "efficienti", "chiaro", "chiara", "chiari", "chiare", "chiarezza",
    "buono", "buona", "buoni", "buone", "puntuale", "puntuali",
    "bravo", "brava", "bravi", "brave", "bravissimo", "bravissima", "bravissimi", "bravissime",
    "complimenti", "utile", "utili", "preciso", "precisa", "precisi", "precise",
    "accogliente", "accoglienti", "accoglienza", "accolto", "accolta", "accolti", "accolte",
    "cordiale", "cordiali", "impeccabile", "impeccabili", "fantastico", "fantastica", "fantastici",
    "meraviglioso", "meravigliosa", "ringrazio", "ringraziamo", "ringraziamento", "ringraziarci",
    "grato", "grata", "grati", "ordinate", "ordinato", "organizzato", "organizzati",
    "collaborazione", "solidarietà", "sorriso", "pulito", "pulita",
    "serietà", "serio", "seria", "umanità", "umano", "umana",
    "bellissima", "bellissimo", "bello", "bella", "bel", "benissimo",
    "piacere", "contento", "contenta", "contenti", "contentissime", "contentissimi", "felice", "felici",
    "prezioso", "preziosa", "preziosi", "calorosa", "caloroso", "apprezzato", "apprezzata",
    "enorme", "entusiasmo", "stupenda", "stupendo", "straordinaria", "straordinario",
    "trasparenza", "gentilezza", "magico", "magica", "aiutate", "aiutati", "importante",
    "positivo", "positiva", "affiatato",
}

PAROLE_NEG: set[str] = {
    "pessimo", "pessima", "pessimi", "pessime", "lento", "lenta", "lenti", "lente",
    "ritardo", "ritardi", "problema", "problemi", "errore", "errori",
    "rotto", "rotta", "rotti", "rotte", "guasto", "guasti", "inutile", "inutili",
    "vergogna", "vergognoso", "vergognosa", "vergognarsi", "truffa",
    "scortese", "scortesi", "maleducato", "maleducata", "maleducati", "maleducate",
    "impossibile", "deluso", "delusa", "delusi", "deluse", "deludente", "deludenti",
    "male", "insoddisfatto", "insoddisfatta", "insoddisfatti", "insoddisfatte",
    "sbagliato", "sbagliata", "sbagliati", "sbagliate", "peggiore", "peggiori",
    "disservizio", "disservizi", "reclamo", "reclami", "rimborso",
    "assurdo", "assurda", "assurdi", "incapaci", "incapace", "attesa",
    "disorganizzazione", "disorganizzato", "disorganizzata", "disorganizzati",
    "caos", "confusione", "spreco", "sprecato", "sprecata", "buttato", "buttati", "buttate", "buttare",
    "rovinata", "rovinato", "rovinati", "rovinate", "avariato", "avariata", "avariati", "avariate",
    "scaduto", "scaduta", "scaduti", "scadute", "scada", "scadono",
    "rifiutato", "rifiutata", "rifiutati", "inaccettabile", "lamentela", "lamentele",
    "grave", "gravi", "fila", "coda", "code", "lunghissime", "chiuso", "chiusa", "chiusure",
    "sporco", "sporca", "mancanza", "disagio", "difficoltà", "scomodo", "scomoda",
    "peccato", "nessuno", "nessuna", "ignorato", "ignorata", "dimenticato", "dimenticata",
    "fatica", "faticosa", "scoperti", "scoperte", "scoperto",
    "aggressivo", "aggressiva", "stress", "sfratto", "sguarniti",
}

BIGRAMMI_POS: set[tuple[str, str]] = {
    ("tutto", "bene"), ("fa", "differenza"), ("pochissimo", "tempo"),
    ("lavoro", "enorme"), ("grande", "squadra"), ("una", "festa"),
    ("una", "famiglia"), ("salvare", "spreco"), ("dallo", "spreco"),
    ("buon", "rapporto"), ("esito", "positivo"), ("andata", "benissimo"),
}

BIGRAMMI_NEG: set[tuple[str, str]] = {
    ("turni", "scoperti"), ("turno", "scoperto"), ("a", "piedi"),
    ("troppi", "pochi"), ("a", "malapena"), ("senza", "nemmeno"),
    ("mai", "ricevuta"), ("mai", "ricevuto"), ("mai", "arrivata"),
    ("rivolgere", "altrove"), ("manca", "frigo"), ("mancanza", "frigorifero"),
    ("mani", "vuote"), ("non", "parte"), ("non", "raffredda"),
    ("senza", "risposta"), ("non", "disponibili"),
    ("mai", "confermato"), ("non", "ricevere"), ("dover", "sospendere"),
}

NEGAZIONI = {"non", "mica", "neanche", "nemmeno", "senza", "neppure", "né", "mai", "nulla", "niente"}
STOP_ART = {"la", "il", "lo", "i", "gli", "le", "un", "una", "di", "del", "della", "dello", "al", "alla", "ai", "alle"}
SUGGERIMENTI = {"forse", "ridurrebbe", "piacerebbe", "potrebbe", "sarebbe", "andrebbero"}
RINFORZI_GRAZIE = {"mille", "infinite", "davvero", "tante", "molto", "cuore", "sempre", "ancora", "tutti"}
RISOLUZIONI = {"risolto", "risolta", "risolti", "risolte"}
PROBLEMI = {"problema", "problemi", "errore", "errori", "guasto", "guasti"}

TAG_RE = re.compile(r"\[[A-Za-z0-9_]+\]")
CONTRAST_RE = re.compile(r"\b(?:ma|però|tuttavia|anche\s+se|unica\s+nota|unico\s+neo|unica\s+pecca)\b")
CLAUSE_RE = re.compile(r"[.,;:!?()\n]+|\b(?:ma|però|tuttavia|mentre|eppure|anche\s+se)\b")
TOKEN_RE = re.compile(r"\b[a-zàèéìòù']+\b")


def predict_sentiment_and_score(text: str) -> tuple[str, float]:
    """Restituisce (sentiment, sentiment_punteggio) con punteggio in [-1.0, +1.0]."""
    cleaned = str(text or "").strip()
    if not cleaned:
        return "neutro", 0.0

    has_excl = "!" in cleaned
    t = TAG_RE.sub(" ", cleaned.lower())
    t = re.sub(r"\b(?:l|un|d|all|dall|nell|sull)'", " ", t)
    has_contrast = bool(CONTRAST_RE.search(t))
    clauses = CLAUSE_RE.split(t)

    pos_pts, neg_pts = 0.0, 0.0

    for clause in clauses:
        tokens = TOKEN_RE.findall(clause)
        if not tokens:
            continue

        raw_bg = set(zip(tokens, tokens[1:]))
        ct = [w for w in tokens if w not in STOP_ART]
        all_bg = raw_bg | set(zip(ct, ct[1:]))

        for bg in all_bg:
            if bg in BIGRAMMI_POS:
                pos_pts += 1.5
            elif bg in BIGRAMMI_NEG:
                neg_pts += 1.5

        has_res = any(w in RISOLUZIONI for w in tokens)
        is_sug = any(w in SUGGERIMENTI for w in tokens)

        for i, tok in enumerate(tokens):
            win = tokens[max(0, i - 3) : i]
            if "e" in win and "né" not in win:
                win = win[len(win) - 1 - win[::-1].index("e") + 1 :]
            neg = any(n in NEGAZIONI for n in win)

            if tok == "grazie":
                vicini = set(tokens[max(0, i - 1) : min(len(tokens), i + 3)])
                rinf = bool(vicini & RINFORZI_GRAZIE) or has_excl or i < len(tokens) - 1
                if neg:
                    neg_pts += 0.5
                else:
                    pos_pts += 1.0 if rinf else 0.5
            elif tok in PAROLE_POS:
                if tok == "consigliato" and "punti" in tokens:
                    continue
                if neg:
                    neg_pts += 1.0
                elif tok in RISOLUZIONI:
                    pos_pts += 1.75 if any(x in PROBLEMI for x in tokens) else 1.0
                else:
                    pos_pts += 0.5 if is_sug else 1.0
            elif tok in PAROLE_NEG:
                if tok in {"spreco", "sprecato", "buttare"} and (
                    {"salvare", "piacerebbe", "evitarlo", "vorremmo", "altrimenti", "rischiamo"} & set(tokens)
                ):
                    continue
                if tok == "ritardo" and "caso" in tokens:
                    continue
                if tok == "fatica" and "animali" in tokens:
                    continue
                if tok == "attesa" and "ridurrebbe" in tokens:
                    continue
                if tok == "nessuno" and "aiuto" in tokens:
                    pos_pts += 0.5
                    continue

                if tok in PROBLEMI and has_res and not neg:
                    neg_pts += 0.5
                elif neg:
                    if tok in {"nessuno", "nessuna"}:
                        neg_pts += 1.2
                    else:
                        pos_pts += 0.4
                else:
                    neg_pts += 1.0

    net = pos_pts - neg_pts
    if has_contrast and pos_pts > 0 and neg_pts > 0 and abs(net) < 1.5:
        label = "neutro"
    elif net > 0.6:
        label = "positivo"
    elif net < -0.6:
        label = "negativo"
    else:
        label = "neutro"

    raw_score = math.tanh(net * 0.42)
    if label == "positivo":
        punteggio = max(0.25, min(0.98, raw_score))
    elif label == "negativo":
        punteggio = min(-0.25, max(-0.98, raw_score))
    else:
        punteggio = max(-0.15, min(0.15, raw_score * 0.25))

    return label, round(float(punteggio), 4)


def infer_punto_id(text: str) -> str | None:
    """Restituisce PR01..PR07 se il testo cita univocamente un singolo punto di ritiro."""
    tl = (text or "").lower()
    found = {pid for name, pid in PUNTI_MAP.items() if re.search(rf"\b{name}\b", tl)}
    return next(iter(found)) if len(found) == 1 else None


def load_dotenv_if_present(env_path: Path) -> None:
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def extract_for_db_if_empty(docx_path: Path) -> list[dict[str, Any]]:
    """Estrae e anonimizza dal Word per l'INSERT iniziale se solidale.messaggio è vuota."""
    from docx import Document

    doc = Document(str(docx_path))
    rows: list[dict[str, Any]] = []
    section: str | None = None
    curr_em: dict[str, Any] | None = None

    def parse_dt(raw: str) -> datetime:
        for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y"):
            try:
                return datetime.strptime(raw.strip(), fmt).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
        return datetime.now(timezone.utc)

    def infer_email_role(sender: str, subj: str) -> str:
        sl = f"{sender} {subj}".lower()
        if any(w in sl for w in ("comune", "istituto comprensivo", "assessorato")):
            return "ente_pubblico"
        if any(w in sl for w in ("punto chieri", "responsabile qualità")):
            return "operatore"
        if any(w in sl for w in ("parrocchia", "cooperativa", "fondazione", "banco alimentare", "coldiretti", "associazione cuori")):
            return "partner"
        if "software" in sl or "gestionale" in sl:
            return "altro"
        return "donatore"

    def flush_em(em: dict[str, Any] | None) -> None:
        if not em:
            return
        ogg = anonymize_text(em["oggetto"]).strip() or None
        body = anonymize_text("\n".join(em["corpo"])).strip()
        rows.append({
            "fonte": "email",
            "ricevuto_il": parse_dt(em["data"]),
            "autore_ruolo": infer_email_role(em["autore"], em["oggetto"]),
            "operatore_id": None,
            "beneficiario_id": None,
            "voto": None,
            "oggetto": ogg,
            "testo_anonimizzato": body,
            "punto_id": infer_punto_id(f"{ogg or ''} {body}"),
        })

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = para.style.name if para.style and para.style.name else ""
        if style_name == "Heading 1" or re.match(r"^[1-4]\.\s+", text):
            flush_em(curr_em)
            curr_em = None
            section = text
            continue
        if not section:
            continue

        if section.startswith("1."):
            if re.match(r"^EMAIL\s+\d+$", text, re.IGNORECASE):
                flush_em(curr_em)
                curr_em = {"data": "", "autore": "", "oggetto": "", "corpo": []}
            elif curr_em is not None:
                tl = text.lower()
                if tl.startswith("data:") and not curr_em["data"]:
                    curr_em["data"] = text.split(":", 1)[1].strip()
                elif tl.startswith(("da:", "autore:")) and not curr_em["autore"]:
                    curr_em["autore"] = text.split(":", 1)[1].strip()
                elif tl.startswith("oggetto:") and not curr_em["oggetto"]:
                    curr_em["oggetto"] = text.split(":", 1)[1].strip()
                else:
                    curr_em["corpo"].append(text)

        elif section.startswith("2."):
            m = re.match(r"^\[(\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2})\]\s*([^:]+):\s*(.+)$", text)
            if m:
                body = anonymize_text(m.group(3).strip())
                rows.append({
                    "fonte": "chat_volontari",
                    "ricevuto_il": parse_dt(m.group(1)),
                    "autore_ruolo": "volontario",
                    "operatore_id": None,
                    "beneficiario_id": None,
                    "voto": None,
                    "oggetto": None,
                    "testo_anonimizzato": body,
                    "punto_id": infer_punto_id(body),
                })

        elif section.startswith("3."):
            if text.startswith("Le note sono riferite"):
                continue
            m = re.match(r"^(\d{2}/\d{2}/\d{4})\s*-\s*(OP\d+)\s*-\s*(B\d+):\s*(.+)$", text)
            if m:
                op_id = m.group(2).upper() if m.group(2).upper() in VALID_OPERATORS else None
                body = anonymize_text(m.group(4).strip())
                rows.append({
                    "fonte": "nota_operatore",
                    "ricevuto_il": parse_dt(m.group(1)),
                    "autore_ruolo": "operatore",
                    "operatore_id": op_id,
                    "beneficiario_id": m.group(3).upper(),
                    "voto": None,
                    "oggetto": None,
                    "testo_anonimizzato": body,
                    "punto_id": infer_punto_id(body),
                })

        elif section.startswith("4."):
            m = re.match(r"^(.+?)\s*\(([^)]+)\)\s*-\s*(\d)/\d\s*-\s*(\d{2}/\d{2}/\d{4})\s*(.+)$", text, re.DOTALL)
            if m:
                raw_role = m.group(2).strip().lower()
                if "volontar" in raw_role:
                    role = "volontario"
                elif "visitat" in raw_role:
                    role = "visitatore"
                else:
                    role = "donatore"
                body = anonymize_text(m.group(5).strip())
                rows.append({
                    "fonte": "recensione",
                    "ricevuto_il": parse_dt(m.group(4)),
                    "autore_ruolo": role,
                    "operatore_id": None,
                    "beneficiario_id": None,
                    "voto": int(m.group(3)),
                    "oggetto": None,
                    "testo_anonimizzato": body,
                    "punto_id": infer_punto_id(body),
                })

    flush_em(curr_em)
    return rows


def enrich_rows(
    db_rows: list[dict[str, Any]],
    clf_service: MessageClassifierService,
) -> list[dict[str, Any]]:
    """Calcola categoria_predetta, confidenza, sentiment, sentiment_punteggio e modello_versione."""
    clf_inputs: list[str] = []
    cleaned_bodies: list[str] = []

    for r in db_rows:
        raw_ogg = r.get("oggetto")
        ogg = "" if raw_ogg is None or str(raw_ogg).strip().lower() in ("", "null", "none") else str(raw_ogg).strip()
        clean_body = anonymize_text(str(r.get("testo_anonimizzato") or "")).strip()
        cleaned_bodies.append(clean_body)
        clf_inputs.append(f"Oggetto: {ogg}. {clean_body}" if ogg else clean_body)

    clf_preds = clf_service.predict_batch(clf_inputs)
    updates: list[dict[str, Any]] = []

    for r, clean_body, full_txt, c_pred in zip(db_rows, cleaned_bodies, clf_inputs, clf_preds):
        sent_label, sent_score = predict_sentiment_and_score(full_txt)
        updates.append({
            "id": int(r["id"]),
            "testo_anonimizzato": clean_body,
            "testo_changed": clean_body != str(r.get("testo_anonimizzato") or "").strip(),
            "categoria_predetta": c_pred["categoria_predetta"],
            "confidenza": c_pred["confidenza"],
            "sentiment": sent_label,
            "sentiment_punteggio": sent_score,
            "modello_versione": c_pred["modello_versione"],
            "punto_id_inferred": infer_punto_id(full_txt),
        })

    return updates


def sql_quote(val: str) -> str:
    return "'" + val.replace("'", "''") + "'"


def export_sql_script(updates: list[dict[str, Any]], out_sql: Path) -> None:
    """Genera un file .sql atomico eseguibile direttamente nel SQL Editor di Supabase."""
    lines = ["BEGIN;"]
    for u in updates:
        set_parts = [
            f"categoria_predetta = {sql_quote(u['categoria_predetta'])}",
            f"confidenza = {u['confidenza']:.4f}",
            f"sentiment = {sql_quote(u['sentiment'])}",
            f"sentiment_punteggio = {u['sentiment_punteggio']:.4f}",
            f"modello_versione = {sql_quote(u['modello_versione'])}",
        ]
        if u["testo_changed"]:
            set_parts.append(f"testo_anonimizzato = {sql_quote(u['testo_anonimizzato'])}")
        if u["punto_id_inferred"]:
            set_parts.append(f"punto_id = COALESCE(punto_id, {sql_quote(u['punto_id_inferred'])})")

        lines.append(f"UPDATE solidale.messaggio SET {', '.join(set_parts)} WHERE id = {u['id']};")
    lines.append("COMMIT;")
    out_sql.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Script SQL generato con successo ({len(updates)} UPDATE): {out_sql}")


def sync_via_postgres(db_url: str, docx_path: Path, clf_service: MessageClassifierService) -> None:
    """Connessione diretta a Supabase Postgres tramite psycopg o psycopg2."""
    conn = None
    try:
        import psycopg  # type: ignore
        conn = psycopg.connect(db_url)
    except ImportError:
        import psycopg2  # type: ignore
        conn = psycopg2.connect(db_url)

    with conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT attname, format_type(atttypid, atttypmod)
                FROM pg_attribute
                WHERE attrelid = 'solidale.messaggio'::regclass
                  AND attname IN ('fonte', 'autore_ruolo', 'sentiment')
                """
            )
            col_types = dict(cur.fetchall())
            sent_type = col_types.get("sentiment", "text")
            fonte_type = col_types.get("fonte", "text")
            ruolo_type = col_types.get("autore_ruolo", "text")

            cur.execute("SELECT count(*) FROM solidale.messaggio;")
            current_count = int(cur.fetchone()[0])
            print(f"Conteggio iniziale solidale.messaggio: {current_count}")

            if current_count == 0:
                cur.execute("SELECT id FROM solidale.beneficiario;")
                valid_ben = {r[0] for r in cur.fetchall()}
                seed_rows = extract_for_db_if_empty(docx_path)
                for sr in seed_rows:
                    ben_id = sr["beneficiario_id"] if sr["beneficiario_id"] in valid_ben else None
                    cur.execute(
                        f"""
                        INSERT INTO solidale.messaggio
                        (fonte, ricevuto_il, autore_ruolo, operatore_id, beneficiario_id, voto, oggetto, testo_anonimizzato, punto_id)
                        VALUES (%s::{fonte_type}, %s, %s::{ruolo_type}, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            sr["fonte"], sr["ricevuto_il"], sr["autore_ruolo"],
                            sr["operatore_id"], ben_id, sr["voto"],
                            sr["oggetto"], sr["testo_anonimizzato"], sr["punto_id"],
                        ),
                    )
                print(f"Inseriti {len(seed_rows)} messaggi anonimizzati dal file Word.")

            cur.execute("SELECT id, oggetto, testo_anonimizzato FROM solidale.messaggio ORDER BY id;")
            db_rows = [
                {"id": r[0], "oggetto": r[1], "testo_anonimizzato": r[2]}
                for r in cur.fetchall()
            ]
            updates = enrich_rows(db_rows, clf_service)

            for u in updates:
                cur.execute(
                    f"""
                    UPDATE solidale.messaggio
                    SET testo_anonimizzato = %s,
                        categoria_predetta = %s,
                        confidenza = %s,
                        sentiment = %s::{sent_type},
                        sentiment_punteggio = %s,
                        modello_versione = %s,
                        punto_id = COALESCE(punto_id, %s)
                    WHERE id = %s
                    """,
                    (
                        u["testo_anonimizzato"],
                        u["categoria_predetta"],
                        u["confidenza"],
                        u["sentiment"],
                        u["sentiment_punteggio"],
                        u["modello_versione"],
                        u["punto_id_inferred"],
                        u["id"],
                    ),
                )

            cur.execute(
                """
                SELECT count(*) AS messaggi,
                       count(*) FILTER (WHERE categoria_predetta IS NOT NULL) AS classificati,
                       count(*) FILTER (WHERE sentiment IS NOT NULL) AS con_sentiment
                FROM solidale.messaggio;
                """
            )
            tot, cls_cnt, snt_cnt = cur.fetchone()
            print("\n=== VERIFICA SUPABASE COMPLETATA ===")
            print(f"messaggi: {tot} | classificati: {cls_cnt} | con_sentiment: {snt_cnt}")

    conn.close()


if __name__ == "__main__":
    load_dotenv_if_present(BASE_DIR / ".env")
    load_dotenv_if_present(BASE_DIR.parent / ".env")

    parser = argparse.ArgumentParser(description="Popola e aggiorna classificazione e sentiment su solidale.messaggio.")
    # Stesso .env del backend (backend/CollegamentoDB/.env, variabili DB_*), se DATABASE_URL non c'è
    load_dotenv_if_present(BASE_DIR.parent.parent / "CollegamentoDB" / ".env")
    url_da_env = os.environ.get("DATABASE_URL")
    if not url_da_env and os.environ.get("DB_HOST"):
        from urllib.parse import quote_plus
        url_da_env = (f"postgresql://{quote_plus(os.environ.get('DB_USER', ''))}:{quote_plus(os.environ.get('DB_PASSWORD', ''))}"
                      f"@{os.environ['DB_HOST']}:{os.environ.get('DB_PORT', '5432')}/{os.environ.get('DB_NAME', 'postgres')}")
    parser.add_argument("--db-url", type=str, default=url_da_env, help="Postgres DATABASE_URL di Supabase (di default dal .env del backend)")
    parser.add_argument("--weights", type=str, default=str(DEFAULT_WEIGHTS), help="Percorso a classifier_weights.joblib")
    parser.add_argument("--docx", type=str, default=str(DEFAULT_DOCX), help="File Word usato solo se la tabella è vuota")
    parser.add_argument("--from-csv", type=str, default=None, help="CSV esportato da Supabase per generare il file .sql offline")
    parser.add_argument("--export-sql", type=str, default="update_solidale_messaggio.sql", help="File .sql generato con --from-csv")
    args = parser.parse_args()

    clf = MessageClassifierService(weights_path=args.weights)

    if args.from_csv:
        with open(args.from_csv, mode="r", encoding="utf-8") as f:
            csv_rows = list(csv.DictReader(f))
        enriched = enrich_rows(csv_rows, clf)
        export_sql_script(enriched, Path(args.export_sql))
    elif args.db_url:
        sync_via_postgres(args.db_url, Path(args.docx), clf)
    else:
        raise SystemExit(
            "Specifica --db-url 'postgresql://...' (o DATABASE_URL in .env) "
            "oppure usa --from-csv messaggi.csv --export-sql update_solidale_messaggio.sql"
        )
