from __future__ import annotations

import argparse
import csv
import io
import json
import logging
from pathlib import Path
import re
from typing import BinaryIO, TypedDict

from docx import Document

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CSV_PATH = BASE_DIR / "local_data" / "messaggi_estratti.csv"

CSV_FIELDNAMES = ["fonte", "data", "autore", "testo"]

# 1. Intestazioni esplicite di blocco (es. EMAIL 01, WHATSAPP 02, NOTA 01, RECENSIONE 01, Fonte: Email)
HEADER_FONTE_RE = re.compile(
    r"^(?:Fonte\s*:\s*(?P<fonte_kv>.+)|"
    r"(?P<tipo>EMAIL|WHATSAPP|MESSAGGIO|CHAT|NOTA(?:\s+OPERATORE)?|NOTE|RECENSIONE|POST|SCHEDA)"
    r"(?:\s+#?\d+)?)$",
    re.IGNORECASE,
)

# 2. Titoli di sezione del documento Word (es. "1. Email di donatori e partner", "3. Note degli operatori sociali")
#    Verifica parole chiave e assenza di punteggiatura finale per non tagliare elenchi numerati nel corpo email.
SECTION_KEYWORDS_RE = re.compile(
    r"\b(?:email|mail|corrispondenz[ae]|messaggi|chat|whatsapp|"
    r"note|operator[ei]|beneficiar[io]|schede|recension[ei]|commenti|"
    r"feedback|post|segnalazion[ei]|valutazion[ei]|comunicazion[ei])\b",
    re.IGNORECASE,
)
NUMBERED_SECTION_RE = re.compile(
    r"^(?:(?:sezione|parte|capitolo)\s+\d+\s*[:.\-–—]?\s*|\d+\s*[.)]\s+).+$",
    re.IGNORECASE,
)
OPERATOR_SECTION_RE = re.compile(
    r"\b(?:note\b.*\boperator[ei]|operator[ei]\s+social[ei]|schede\s+beneficiar|note\s+riservat|note\s+intern)",
    re.IGNORECASE,
)

# 3. Formati inline per Chat / WhatsApp (es. "[12/10/2025 08:30] Chiara: Testo..." o "12/10/2025, 08:30 - Chiara: Testo...")
CHAT_BRACKET_RE = re.compile(
    r"^\[(?P<data>\d{1,2}/\d{1,2}/\d{2,4}(?:[\s,]+\d{1,2}[:.]\d{2})?)\]\s*"
    r"(?P<autore>[^:\n]{1,80}):\s*(?P<testo>.+)$"
)
CHAT_DASH_RE = re.compile(
    r"^(?P<data>\d{1,2}/\d{1,2}/\d{2,4},?\s+\d{1,2}[:.]\d{2})\s*[-–—]\s*"
    r"(?P<autore>[^:\n]{1,80}):\s*(?P<testo>.+)$"
)

# 4. Formati inline per Recensioni pubbliche (es. "Chiara V. (donatrice) - 5/5 - 18/11/2022")
_RATING_PAT = r"(?:\d(?:[.,]\d)?\s*/\s*5|\d\s*stelle|[★⭐]{1,5}[☆]{0,4})"
_DATE_PAT = r"\d{1,2}/\d{1,2}/\d{2,4}"

REVIEW_AUTHOR_FIRST_RE = re.compile(
    rf"^(?P<autore>[A-ZÀ-Ü][^\n]{{1,80}}?)\s*[-–—]\s*"
    rf"(?:(?P<voto1>{_RATING_PAT})\s*[-–—]\s*(?P<data1>{_DATE_PAT})"
    rf"|(?P<data2>{_DATE_PAT})\s*[-–—]\s*(?P<voto2>{_RATING_PAT}))"
    rf"(?:\s*(?:[-–—:]\s*|\s+)(?P<testo>.+))?$",
    re.IGNORECASE,
)
REVIEW_DATE_FIRST_RE = re.compile(
    rf"^(?P<data>{_DATE_PAT})\s*[-–—]\s*(?P<autore>[A-ZÀ-Ü][^\n]{{1,80}}?)\s*[-–—]\s*"
    rf"(?P<voto>{_RATING_PAT})(?:\s*(?:[-–—:]\s*|\s+)(?P<testo>.+))?$",
    re.IGNORECASE,
)

# 5. Formato inline per Note Operatore (es. "[14/09/2025] OP01 - B0360: ...")
OPERATOR_INLINE_RE = re.compile(
    r"^(?:\[?(?P<data>\d{1,2}/\d{1,2}/\d{2,4})\]?\s*[-–—:|]?\s*)?"
    r"(?:operatore\s*)?(?P<op>OP\d{2,4})\b[^\n]*?\b(?:beneficiario\s*)?(?P<ben>B\d{3,5})\b"
    r"(?:\s*[:\-–—]\s*(?P<testo>.*))?$",
    re.IGNORECASE,
)

SEPARATOR_RE = re.compile(r"^[-_*=]{3,}$")

INTESTAZIONI_AUTORE = ("da:", "autore:", "mittente:", "operatore:", "utente:")
INTESTAZIONI_DATA = ("data:", "inviato il:", "del:")

OPERATOR_SOURCE_TYPES = {"NOTA", "NOTE", "NOTA OPERATORE", "SCHEDA"}


class ExtractedMessage(TypedDict):
    fonte: str
    data: str
    autore: str
    testo: str


DocxInput = str | Path | bytes | BinaryIO


def _normalize_source_label(raw_label: str) -> str:
    """Normalizza l'etichetta della fonte rimuovendo il progressivo numerico (es. 'EMAIL 01' -> 'EMAIL')."""
    cleaned = re.sub(r"\s+#?\d+$", "", raw_label.strip().upper())
    cleaned = re.sub(r"\s+", " ", cleaned)
    if cleaned in OPERATOR_SOURCE_TYPES:
        return "NOTA_OPERATORE"
    if cleaned == "MESSAGGIO":
        return "CHAT"
    return cleaned


def _is_section_heading(text: str, style_name: str) -> bool:
    style_low = style_name.lower()
    is_word_heading = (
        style_low.startswith(("heading", "titolo"))
        and "subtitle" not in style_low
        and "sottotitolo" not in style_low
    )
    if is_word_heading and (NUMBERED_SECTION_RE.match(text) or SECTION_KEYWORDS_RE.search(text)):
        return True
    if (
        len(text) <= 100
        and not text.endswith((".", ",", ";", ":"))
        and NUMBERED_SECTION_RE.match(text)
        and SECTION_KEYWORDS_RE.search(text)
    ):
        return True
    return False


def _match_review_header(text: str) -> tuple[str, str, str] | None:
    """Se il paragrafo è l'intestazione di una recensione, restituisce (data, autore, testo_inline)."""
    m1 = REVIEW_AUTHOR_FIRST_RE.match(text)
    if m1:
        rev_date = (m1.group("data1") or m1.group("data2") or "N/D").strip()
        return rev_date, m1.group("autore").strip(), (m1.group("testo") or "").strip()

    m2 = REVIEW_DATE_FIRST_RE.match(text)
    if m2:
        return m2.group("data").strip(), m2.group("autore").strip(), (m2.group("testo") or "").strip()

    return None


def _load_docx(docx_source: DocxInput) -> Document:
    if isinstance(docx_source, (str, Path)):
        path = Path(docx_source)
        if not path.exists():
            raise FileNotFoundError(
                f"File Word non trovato in '{path}'. "
                "Verifica il percorso o passa --docx percorso/file.docx."
            )
        return Document(str(path))
    if isinstance(docx_source, bytes):
        return Document(io.BytesIO(docx_source))
    return Document(docx_source)


def _write_messages_csv(messages: list[ExtractedMessage], csv_path: str | Path) -> int:
    out_file = Path(csv_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with open(out_file, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES)
        writer.writeheader()
        for msg in messages:
            writer.writerow(msg)
    return len(messages)


class MessageExtractorService:
    """
    Servizio di estrazione e strutturazione messaggi da file Word (.docx) per il Backend.
    Estrae Email, Chat/WhatsApp e Recensioni, escludendo di default le Note degli Operatori Sociali.
    """

    def __init__(
        self,
        include_operator_notes: bool = False,
        normalize_source: bool = True,
    ) -> None:
        self.include_operator_notes = include_operator_notes
        self.normalize_source = normalize_source

    def extract_messages(
        self,
        docx_source: DocxInput,
        include_operator_notes: bool | None = None,
    ) -> list[ExtractedMessage]:
        """
        Estrae i messaggi dal documento Word restituendo una lista di dizionari
        con chiavi: 'fonte', 'data', 'autore', 'testo'.
        Accetta un percorso file (str/Path), bytes grezzi o uno stream binario (es. upload HTTP).
        """
        allow_notes = (
            self.include_operator_notes
            if include_operator_notes is None
            else include_operator_notes
        )
        doc = _load_docx(docx_source)

        messages: list[ExtractedMessage] = []
        skipped_notes = 0
        in_operator_section = False

        current_msg: dict[str, str] | None = None
        current_text: list[str] = []
        current_is_operator_note = False

        def flush_current() -> None:
            nonlocal current_msg, current_text, current_is_operator_note, skipped_notes
            if current_msg is None:
                return
            body = "\n".join(current_text).strip()
            if body:
                if current_is_operator_note and not allow_notes:
                    skipped_notes += 1
                else:
                    messages.append(
                        {
                            "fonte": current_msg.get("fonte", "N/D"),
                            "data": current_msg.get("data", "N/D"),
                            "autore": current_msg.get("autore", "N/D"),
                            "testo": body,
                        }
                    )
            current_msg = None
            current_text = []
            current_is_operator_note = False

        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue

            if SEPARATOR_RE.match(text):
                flush_current()
                continue

            style_name = para.style.name if para.style and para.style.name else ""

            # 1. Cambio di sezione (chiude sempre il messaggio aperto per non accodare sezioni successive)
            if _is_section_heading(text, style_name):
                flush_current()
                in_operator_section = bool(OPERATOR_SECTION_RE.search(text))
                continue

            # Vincolo privacy: scarta integralmente la Sezione 3 (Note degli operatori sociali)
            if in_operator_section and not allow_notes:
                if HEADER_FONTE_RE.match(text) or OPERATOR_INLINE_RE.match(text):
                    skipped_notes += 1
                continue

            # 2. Intestazione esplicita (es. EMAIL 01, WHATSAPP 02, NOTA 01, RECENSIONE 01, Fonte: ...)
            m_header = HEADER_FONTE_RE.match(text)
            if m_header:
                flush_current()
                raw_fonte = (m_header.group("fonte_kv") or m_header.group(0)).strip().upper()
                norm_fonte = _normalize_source_label(raw_fonte)
                is_note = in_operator_section or (norm_fonte == "NOTA_OPERATORE")
                current_msg = {
                    "fonte": norm_fonte if self.normalize_source else raw_fonte,
                }
                current_is_operator_note = is_note
                continue

            # 3. Messaggio inline di Chat / WhatsApp (es. "[12/10/2025 08:30] Chiara: ...")
            m_chat = CHAT_BRACKET_RE.match(text) or CHAT_DASH_RE.match(text)
            if m_chat:
                flush_current()
                current_msg = {
                    "fonte": "CHAT",
                    "data": m_chat.group("data").strip(),
                    "autore": m_chat.group("autore").strip(),
                }
                current_text = [m_chat.group("testo").strip()]
                current_is_operator_note = in_operator_section
                continue

            # 4. Nota operatore inline fuori sezione (es. "[14/09/2025] OP01 - B0360: ...")
            m_op = OPERATOR_INLINE_RE.match(text)
            if m_op:
                flush_current()
                if not allow_notes:
                    skipped_notes += 1
                    continue
                current_msg = {
                    "fonte": "NOTA_OPERATORE",
                    "data": (m_op.group("data") or "N/D").strip(),
                    "autore": m_op.group("op").upper().strip(),
                }
                inline_body = (m_op.group("testo") or "").strip()
                current_text = [inline_body] if inline_body else []
                current_is_operator_note = True
                continue

            # 5. Intestazione inline di Recensione (es. "Chiara V. (donatrice) - 5/5 - 18/11/2022")
            rev_parsed = _match_review_header(text)
            if rev_parsed is not None:
                flush_current()
                rev_date, rev_author, inline_rev_text = rev_parsed
                current_msg = {
                    "fonte": "RECENSIONE",
                    "data": rev_date,
                    "autore": rev_author,
                }
                current_text = [inline_rev_text] if inline_rev_text else []
                current_is_operator_note = in_operator_section
                continue

            # Ignora introduzione del file o sottotitoli di sezione prima del primo messaggio
            if current_msg is None:
                continue

            text_lower = text.lower()

            # 6. Metadati iniziali del blocco (Data / Da / Autore) prima del corpo testo
            if not current_text and text_lower.startswith(INTESTAZIONI_DATA):
                current_msg["data"] = text.split(":", 1)[-1].strip()
            elif not current_text and text_lower.startswith(INTESTAZIONI_AUTORE):
                current_msg["autore"] = text.split(":", 1)[-1].strip()
            else:
                current_text.append(text)

        flush_current()

        logger.info(
            "Estrazione completata: %d messaggi estratti (note operatore escluse: %d).",
            len(messages),
            skipped_notes,
        )
        return messages

    def extract_to_csv(
        self,
        docx_source: DocxInput,
        csv_path: str | Path,
        include_operator_notes: bool | None = None,
    ) -> int:
        """Estrae i messaggi dal Word e li salva in CSV UTF-8, restituendo il numero di righe."""
        messages = self.extract_messages(
            docx_source,
            include_operator_notes=include_operator_notes,
        )
        return _write_messages_csv(messages, csv_path)

    def extract_to_json(
        self,
        docx_source: DocxInput,
        json_path: str | Path,
        include_operator_notes: bool | None = None,
    ) -> int:
        """Estrae i messaggi dal Word e li salva in JSON UTF-8, restituendo il numero di record."""
        messages = self.extract_messages(
            docx_source,
            include_operator_notes=include_operator_notes,
        )
        out_file = Path(json_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(
            json.dumps(messages, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return len(messages)


_default_service: MessageExtractorService | None = None


def _get_default_service() -> MessageExtractorService:
    global _default_service
    if _default_service is None:
        _default_service = MessageExtractorService(include_operator_notes=False)
    return _default_service


def extract_messages(
    docx_source: DocxInput,
    include_operator_notes: bool = False,
) -> list[ExtractedMessage]:
    """Funzione rapida per il backend: restituisce la lista di messaggi strutturati."""
    return _get_default_service().extract_messages(
        docx_source,
        include_operator_notes=include_operator_notes,
    )


def extract_messages_to_csv(
    docx_path: str | Path,
    csv_path: str | Path,
    include_operator_notes: bool = False,
) -> int:
    """Funzione compatibile col notebook Colab: estrae i messaggi dal Word e salva il CSV."""
    return _get_default_service().extract_to_csv(
        docx_path,
        csv_path,
        include_operator_notes=include_operator_notes,
    )


def _run_self_test() -> None:
    """Esegue un test in memoria se nella cartella del backend non è presente alcun file .docx."""
    sample_doc = Document()
    sample_doc.add_paragraph("Archivio Comunicazioni Buby Solidale - Test")
    sample_doc.add_paragraph("Documento di verifica automatica del modulo extractor.py.")

    # Uso di paragrafi Normal (anche senza stile Heading) per simulare entrambi i casi reali
    sample_doc.add_paragraph("1. Email di donatori e partner")
    sample_doc.add_paragraph("EMAIL 01")
    sample_doc.add_paragraph("Data: 09/09/2025")
    sample_doc.add_paragraph("Da: Marta Ferraro - Supermercato Il Girasole")
    sample_doc.add_paragraph("Oggetto: Eccedenze reparto ortofrutta")
    sample_doc.add_paragraph("Buongiorno, abbiamo 40 kg di frutta e verdura disponibili per il ritiro:")
    sample_doc.add_paragraph("1. Mele (25 kg)")
    sample_doc.add_paragraph("2. Carote (15 kg)")

    sample_doc.add_paragraph("2. Messaggi dei volontari")
    sample_doc.add_paragraph("Estratto della chat operativa interna.")
    sample_doc.add_paragraph("[12/10/2025 08:30] Chiara: Ragazzi chi riesce a coprire il turno di sabato a Collegno?")

    sample_doc.add_paragraph("3. Note degli operatori sociali")
    sample_doc.add_paragraph("NOTA 01")
    sample_doc.add_paragraph("Data: 14/10/2025")
    sample_doc.add_paragraph("Operatore: OP01")
    sample_doc.add_paragraph("Beneficiario B0360: colloquio riservato, non esportare mai verso servizi esterni.")

    sample_doc.add_paragraph("4. Recensioni e commenti pubblici")
    sample_doc.add_paragraph("Chiara V. (donatrice) - 5/5 - 18/11/2022")
    sample_doc.add_paragraph("Ho portato diverse borse al punto di Mirafiori. Volontari gentilissimi!")

    buf = io.BytesIO()
    sample_doc.save(buf)

    service = MessageExtractorService(include_operator_notes=False)
    extracted = service.extract_messages(buf.getvalue())

    assert len(extracted) == 3, f"Attesi 3 messaggi (esclusa nota operatore), ottenuti {len(extracted)}"
    assert all(m["fonte"] != "NOTA_OPERATORE" for m in extracted), "ERRORE: nota operatore non filtrata!"
    assert "1. Mele (25 kg)" in extracted[0]["testo"], "ERRORE: elenco numerato nel corpo email troncato!"
    assert "Chiara:" not in extracted[0]["testo"], "ERRORE: la sezione 2 non deve finire dentro l'ultima email!"

    print("Self-test in memoria completato con successo (3 messaggi estratti, 1 nota operatore esclusa):\n")
    for idx, msg in enumerate(extracted, start=1):
        print(f"--- Messaggio {idx:02d} [{msg['fonte']}] ({msg['data']}) - {msg['autore']} ---")
        print(f"{msg['testo']}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Estrae i messaggi strutturati da un file Word (.docx) escludendo le note operatore."
    )
    parser.add_argument(
        "--docx",
        type=str,
        default=None,
        help="Percorso al file Word da estrarre (opzionale: se assente esegue un self-test in memoria)",
    )
    parser.add_argument(
        "--output-csv",
        type=str,
        default=str(DEFAULT_CSV_PATH),
        help="Percorso di salvataggio locale del CSV estratto (protetto da .gitignore)",
    )
    args = parser.parse_args()

    candidate_docx: Path | None = None
    if args.docx:
        candidate_docx = Path(args.docx)
    else:
        for fallback_name in ("comunicazioni_e_note_storico_4_anni.docx", "comunicazioni_e_note.docx"):
            candidate = BASE_DIR / fallback_name
            if candidate.exists():
                candidate_docx = candidate
                break

    if candidate_docx is None:
        _run_self_test()
    else:
        service = MessageExtractorService(include_operator_notes=False)
        records = service.extract_messages(candidate_docx)
        total = _write_messages_csv(records, args.output_csv)

        counts: dict[str, int] = {}
        for r in records:
            counts[r["fonte"]] = counts.get(r["fonte"], 0) + 1

        print(f"File analizzato      : {candidate_docx}")
        print(f"Messaggi estratti    : {total} (note operatore escluse per privacy)")
        print(f"Dettaglio per canale : {counts}")
        print(f"CSV salvato in       : {args.output_csv}")
