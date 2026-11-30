import csv
import re
from docx import Document

# Riconosce l'inizio di un nuovo messaggio (es. EMAIL 01, WHATSAPP 02, NOTA 01, RECENSIONE 01)
HEADER_FONTE_RE = re.compile(
    r"^(?:Fonte\s*:\s*.+|(?:EMAIL|WHATSAPP|MESSAGGIO|NOTA|NOTE|RECENSIONE|POST)(?:\s+\d+)?)$"
)

# Riconosce i titoli di sezione del documento (es. "1. Email di donatori e partner")
TITOLO_SEZIONE_RE = re.compile(r"^\d+\.\s+[A-ZÀ-Ü]")

INTESTAZIONI_AUTORE = ("da:", "autore:", "mittente:", "operatore:", "utente:")
INTESTAZIONI_DATA = ("data:", "inviato il:", "del:")


def extract_messages_to_csv(docx_path: str, csv_path: str) -> int:
    """
    Legge il file Word, estrae una riga per messaggio (fonte, data, autore, testo)
    ignorando introduzione e titoli di sezione, e salva il CSV.
    """
    doc = Document(docx_path)
    messages = []

    current_msg = None
    current_text = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue

        # 1. Se incontra l'intestazione di un nuovo messaggio (es. EMAIL 01)
        if HEADER_FONTE_RE.match(text):
            if current_msg is not None:
                current_msg["testo"] = "\n".join(current_text).strip()
                messages.append(current_msg)

            fonte_val = text.split(":", 1)[-1].strip().upper()
            current_msg = {"fonte": fonte_val}
            current_text = []
            continue

        # Ignora tutto ciò che precede il primo messaggio (titolo e intro del file)
        if current_msg is None:
            continue

        # Ignora i titoli numerati delle sezioni (es. "2. Messaggi dei volontari")
        if TITOLO_SEZIONE_RE.match(text):
            continue

        text_lower = text.lower()

        # 2. Estrazione metadati (solo prima che inizi il corpo del messaggio)
        if not current_text and text_lower.startswith(INTESTAZIONI_DATA):
            current_msg["data"] = text.split(":", 1)[-1].strip()
        elif not current_text and text_lower.startswith(INTESTAZIONI_AUTORE):
            current_msg["autore"] = text.split(":", 1)[-1].strip()
        else:
            # 3. Corpo del messaggio
            current_text.append(text)

    # Salva l'ultimo messaggio
    if current_msg is not None:
        current_msg["testo"] = "\n".join(current_text).strip()
        messages.append(current_msg)

    # Scrittura del CSV
    with open(csv_path, mode="w", newline="", encoding="utf-8") as f:
        fieldnames = ["fonte", "data", "autore", "testo"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for msg in messages:
            writer.writerow({
                "fonte": msg.get("fonte", "N/D"),
                "data": msg.get("data", "N/D"),
                "autore": msg.get("autore", "N/D"),
                "testo": msg.get("testo", ""),
            })

    assert len(messages) > 0, "Nessun messaggio estratto dal file Word"
    return len(messages)


if __name__ == "__main__":
    numero_messaggi = extract_messages_to_csv("comunicazioni_e_note.docx", "messaggi_estratti.csv")
    print(f"[OK] Estrazione completata: {numero_messaggi} messaggi salvati in messaggi_estratti.csv")