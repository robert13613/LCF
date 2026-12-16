from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import re

from docx import Document
import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, f1_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DOCX_PATH = BASE_DIR / "comunicazioni_e_note_storico_4_anni.docx"
DEFAULT_WEIGHTS_PATH = BASE_DIR / "classifier_weights.joblib"
MODEL_VERSION = "tfidf_logreg_anon_v2"

# Entità di dominio da preservare durante l'anonimizzazione
PROTECTED_ENTITIES: list[str] = [
    "Istituto Comprensivo Don Milani",
    "scuola Don Milani",
    "Parrocchia San Giuseppe",
    "San Giuseppe",
    "Cascina Bellavista",
    "Pasticceria Torinese",
    "Supermercato Il Girasole",
    "Il Girasole",
    "Dolciaria Piemontese",
    "Panificio Dolci Forme",
    "Cooperativa Il Ponte",
    "Latteria Alpina",
    "Coldiretti Torino",
    "Acque Minerali Valsusa",
    "Fondazione Sostegno Piemonte",
    "Associazione Cuori Aperti",
    "Banco Alimentare Locale",
    "Alpine Hotel Group",
    "Venaria Reale",
    "Pino Torinese",
    "Settimo Torinese",
    "Pomodoro Day",
    "Buby Solidale",
]

ITALIAN_FIRST_NAMES: set[str] = {
    "alberto", "alessandro", "alessia", "alessio", "andrea", "anna", "antonio",
    "beatrice", "bruno", "carla", "carlo", "chiara", "claudia", "claudio",
    "cristina", "daniele", "dario", "davide", "elena", "elisa", "enrico",
    "enzo", "fabio", "fabrizio", "federica", "federico", "filippo", "franca",
    "francesca", "francesco", "franco", "giacomo", "gianfranco", "gianni",
    "giorgio", "giovanna", "giovanni", "giulia", "giuseppe", "ivan", "laura",
    "lorenzo", "luca", "lucia", "luigi", "luisa", "marco", "maria", "marisa",
    "marta", "massimo", "matteo", "michele", "monica", "nadia", "ornella",
    "paola", "paolo", "patrizia", "peter", "pietro", "renato", "riccardo",
    "rita", "roberta", "roberto", "rosa", "samuele", "sandro", "sara",
    "silvia", "simona", "simone", "sofia", "stefania", "stefano", "teresa",
    "tommaso", "valentina", "walter",
}

KNOWN_SURNAMES: set[str] = {
    "aimone", "barbero", "bellini", "beltrame", "bosio", "bruno", "cattaneo",
    "colombo", "costa", "ferraris", "ferraro", "ferretti", "fiorio", "gallo",
    "gamba", "greco", "lang", "marangon", "marchetti", "martini", "neri",
    "occelli", "ottone", "pellegrino", "riva", "romano", "rossetti", "rossi",
    "ruffino", "sartori", "serra",
}

NON_NAME_CAPITALIZED: set[str] = {
    "barriera", "mirafiori", "moncalieri", "collegno", "chieri", "nichelino",
    "venaria", "reale", "torino", "turin", "grugliasco", "trofarello", "sestriere",
    "piemonte", "valsusa", "italia", "natale", "pasqua", "agosto", "settembre",
    "ottobre", "novembre", "dicembre", "gennaio", "febbraio", "marzo", "aprile",
    "maggio", "giugno", "luglio", "sabato", "domenica", "lunedì", "martedì",
    "mercoledì", "giovedì", "venerdì", "oggetto", "data", "cordiali", "distinti",
    "saluti", "grazie", "buongiorno", "buonasera", "salve", "ciao", "gentile",
    "gentili", "cari", "spett", "ufficio", "responsabile", "presidente",
}

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
CF_RE = re.compile(r"\b[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]\b", re.IGNORECASE)
PHONE_RE = re.compile(
    r"(?<!\d)(?:\+39[\s.-]?|0039[\s.-]?)?"
    r"(?:0\d{1,3}[\s.-]?\d{3,4}[\s.-]?\d{3,4}|3\d{2}[\s.-]?\d{3}[\s.-]?\d{4})(?!\d)"
)
TITLE_NAME_RE = re.compile(
    r"\b(?:Dott\.?(?:ssa)?|Dr\.?(?:ssa)?|Sig\.?(?:ra)?|Prof\.?(?:ssa)?|Ing\.?|Avv\.?|don|padre|suor|Famiglia)\s+"
    r"[A-ZÀ-Ü][a-zà-ü]+(?:\s+(?:(?:De|Di|Del|Della|Dal|La|Lo)\s+)?[A-ZÀ-Ü][a-zà-ü]+){0,2}"
)
CAP_SEQ_RE = re.compile(
    r"\b([A-ZÀ-Ü][a-zà-ü]+)(?:\s+((?:De|Di|Del|Della|Dal|La|Lo)\s+[A-ZÀ-Ü][a-zà-ü]+|[A-ZÀ-Ü][a-zà-ü]+(?:\s+[A-ZÀ-Ü][a-zà-ü]+)?))?\b"
)
PLACEHOLDER_TAG_RE = re.compile(
    r"\[(?:PERSONA|NOME|TELEFONO|EMAIL|CODICE_FISCALE|CF|DATO_NASCOSTO)\]",
    re.IGNORECASE,
)


def anonymize_text(text: str) -> str:
    """Oscura email, CF, telefoni, nomi completi e nomi propri singoli con i tag standard."""
    if not text:
        return ""
    out = str(text)

    protected_map: dict[str, str] = {}
    for idx, phrase in enumerate(sorted(PROTECTED_ENTITIES, key=len, reverse=True)):
        pat = re.compile(re.escape(phrase), re.IGNORECASE)

        def _protect(match: re.Match, i: int = idx) -> str:
            key = f"__PROT_{i}_{len(protected_map)}__"
            protected_map[key] = match.group(0)
            return key

        out = pat.sub(_protect, out)

    out = EMAIL_RE.sub("[EMAIL]", out)
    out = CF_RE.sub("[CODICE_FISCALE]", out)
    out = PHONE_RE.sub("[TELEFONO]", out)
    out = TITLE_NAME_RE.sub("[PERSONA]", out)

    def _replace_cap_names(match: re.Match) -> str:
        full = match.group(0)
        parts = full.split()
        low_parts = [p.lower() for p in parts]

        if len(parts) >= 2:
            if low_parts[0] in ITALIAN_FIRST_NAMES and low_parts[1] not in NON_NAME_CAPITALIZED:
                return "[PERSONA]"
            if low_parts[-1] in KNOWN_SURNAMES and low_parts[0] not in NON_NAME_CAPITALIZED:
                return "[PERSONA]"
            if low_parts[0] in ITALIAN_FIRST_NAMES and low_parts[1] in NON_NAME_CAPITALIZED:
                return f"[PERSONA] {' '.join(parts[1:])}"
            return full

        if low_parts[0] in ITALIAN_FIRST_NAMES or low_parts[0] in KNOWN_SURNAMES:
            return "[PERSONA]"
        return full

    out = CAP_SEQ_RE.sub(_replace_cap_names, out)
    out = re.sub(r"\[PERSONA\](?:\s+\[PERSONA\])+", "[PERSONA]", out)

    for key, val in protected_map.items():
        out = out.replace(key, val)

    return out


def strip_placeholders_for_tfidf(text: str) -> str:
    """Rimuove i tag [PERSONA], [TELEFONO], ecc. prima della vettorizzazione TF-IDF."""
    cleaned = PLACEHOLDER_TAG_RE.sub(" ", str(text or ""))
    return re.sub(r"\s+", " ", cleaned).strip()


# Pattern per le 6 categorie esatte richieste da solidale.messaggio (in minuscolo)
CATEGORY_PATTERNS: dict[str, list[str]] = {
    "amministrazione_e_report": [
        r"\battestat[oi]\b", r"\bricevut[ae]\b", r"\bdetrazion[ei]\b", r"\bfiscal[ei]\b",
        r"\brelazion[ei]\s+(?:trimestral|primo|quarto|sull'attivit)", r"\bbando\s+contributi\b",
        r"\bdati\s+di\s+impatto\b", r"\bbilancio\s+(?:sociale|di\s+sostenibilit)",
        r"\bfattore\s+di\s+conversione\b", r"\bnuclei\s+(?:serviti|assistiti|seguiti)\b",
        r"\bdichiarazione(?:\s+dei\s+redditi)?\b", r"\bconvenzione\b", r"\bconsuntivo\b",
        r"\bcondividete\s+i\s+dati\b", r"\bcome\s+funziona\s+la\s+registrazione\b",
        r"\briepilogo\s+(?:annuale|completo|dei\s+kg|delle\s+attivit)\b",
        r"\bprima\s+registrazione\b", r"\bcolloquio\s+di\s+(?:aggiornamento|verifica)\b",
        r"\bisee\b", r"\bregole\s+di\s+delega\b", r"\bscheda\s+(?:posta\s+)?in\s+sospeso\b",
        r"\bsportello\s+lavoro\b", r"\bservizi\s+(?:sociali|del\s+comune)\b",
        r"\bpercorso\s+di\s+reinserimento\b", r"\brete\s+parrocchiale\b", r"\bkit\s+neonato\b",
        r"\bofferta\s+software\b", r"\bsoftware\s+gestione\s+magazzino\b", r"\bdemo\s+gratuita\b",
        r"\bsenza\s+essere\s+registrato\b", r"\bsenza\s+(?:scheda|documenti)\b",
    ],
    "turni_e_volontari": [
        r"\bturn[oi]\b", r"\bsostituirm[io]\b", r"\bcoprire\s+il\b", r"\bsotto\s+organico\b",
        r"\bfoglio\s+(?:aggiornato\s+dei\s+turni|presenze|delle\s+presenze)\b",
        r"\bfare\s+volontariato\b", r"\bnuova\s+volontaria\b", r"\bcandidata\s+sul\s+modulo\b",
        r"\binfluenza\b", r"\bfebbre\b", r"\bsolo\s+in\s+(?:due|2)\b", r"\bpochi\s+volontari\b",
        r"\bgruppo\s+di\s+riserva\b", r"\bvolontari\s+di\s+riserva\b", r"\bsubentrare\b",
        r"\bsiamo\s+rimasti\s+in\s+due\b", r"\bpasso\s+io\s+tra\s+mezz'ora\b",
        r"\bci\s+(?:penso|vado)\s+io\b", r"\bio\s+ci\s+sono\s+dalle\b",
        r"\bdarci\s+una\s+mano\s+il\s+gioved", r"\bchi\s+c'è\s+gioved",
        r"\beravamo\s+in\s+due\s+su\s+tre\b", r"\bmediazione\s+linguistica\b",
        r"\bservono\s+(?:almeno\s+)?(?:3-4|4|braccia)\b",
    ],
    "criticita_e_reclami": [
        r"\bcatena\s+del\s+freddo\b", r"\bsospendere\s+le\s+donazioni\b",
        r"\bbuttate?\s+nel\s+bidone\b", r"\bvicino\s+ai\s+bidoni\b",
        r"\byogurt\s+(?:respinti|in\s+giacenza.*scaduti|scaduti)\b",
        r"\bproblema\s+con(?:segna)?\s+(?:freschi|yogurt)\b",
        r"\bnon\s+hanno\s+potuto\s+prenderle\b", r"\bmanca(?:nza\s+di)?\s+(?:il\s+)?frigo(?:rifero)?\b",
        r"\bsenza\s+frigo\b", r"\bnon\s+c'(?:è|era)\s+il\s+frigo", r"\bnon\s+hanno\s+il\s+frigorifero\b",
        r"\baspettato\s+(?:quasi\s+mezz'ora|40\s+minuti)\b", r"\bmai\s+confermato\b",
        r"\bnessun\s+riscontro\b", r"\bfrutta\s+rovinata\b", r"\bconfezione\s+rotta\b",
        r"\bfurgone\s+(?:non\s+parte|fermo|ha\s+fatto\s+fatica|ogni\s+tanto\s+ci\s+lascia\s+a\s+piedi|ci\s+lascia\s+a\s+piedi)\b",
        r"\brumore\s+strano\b", r"\bchiude\s+male\b", r"\bnon\s+raffredda\b",
        r"\bpane\s+nel\s+bidone\b", r"\bdato\s+meno\s+di\s+quanto\s+concordato\b",
        r"\ba\s+mani\s+vuote\b", r"\bgià\s+un\s+po'\s+appassite\b",
        r"\bpiù\s+cibo\s+di\s+quanto\s+riescano\s+a\s+distribuire\b",
        r"\bmolta\s+roba\s+sembra\s+non\s+essere\s+usata\b",
        r"\bnessuno\s+mi\s+ha\s+(?:mai\s+)?(?:contattat|richiamat)\b",
        r"\bmai\s+ricevut[ao]\b", r"\bmai\s+arrivat[ao]\b", r"\bancora\s+aspettando\b",
        r"\baspetto\s+ancora\s+la\s+ricevuta\b",
        r"\bnon\s+disponibili\s+in\s+giacenza\b", r"\bnon\s+ricevere\s+da\s+tre\s+settimane\b",
        r"\bnon\s+aver\s+trovato\s+verdura\b", r"\bspesso\s+scarseggiano\b",
        r"\bvergognarsi\s+della\s+coda\b", r"\bimbarazzo\s+nella\s+coda\b",
        r"\batteggiamento\s+aggressivo\b", r"\blieve\s+tensione\s+al\s+banco\b",
        r"\bsembra\s+non\s+stare\s+bene\b",
    ],
    "offerta_donazione": [
        r"\bdonar(?:e|la|le|vi)\b", r"\bdonazion[ei]\s+(?:pasta|uova|acqua|bancale|cibo|prodotti)\b",
        r"\bpanettoni\b.*\bscadenza\b", r"\buova\s+di\s+pasqua\b.*\bscadenza\b",
        r"\bfuori\s+calibro\b", r"\blotto\s+fine\s+serie\b", r"\bfine\s+(?:lotto|stock)\b",
        r"\berrore\s+(?:di\s+etichetta|stampa)\b", r"\bpomodoro\s+day\b",
        r"\bgiornata\s+(?:raccolta\s+pomodori|del\s+pomodoro)\b",
        r"\bcolletta\s+alimentare\s+(?:scuola|d'autunno)\b",
        r"\braccolta\s+(?:alimentare\s+scuola|in\s+parrocchia|parrocchiale)\b",
        r"\bpane\s+invenduto\b", r"\bpasti\s+avanzati\b", r"\bcibo\s+per\s+(?:cani|animali)\b",
        r"\bsurplus\s+packaged\b", r"\bformaggi\s+freschi\b", r"\beccedenz[ae]\s+(?:formaggi|reparto|freschi)\b",
        r"\bbottiglie\s+d'acqua\b", r"\b[12]\s+bancal[ei]\s+di\s+acqua\b",
        r"\bdetersivi\s+e\s+saponi\b", r"\bprodotti\s+non\s+alimentari\b", r"\bserata\s+con\s+raccolta\b",
        r"\bmele\s+e\s+kiwi\b", r"\blatticini\s+freschi\s+con\s+scadenza\b", r"\byogurt\s+in\s+eccedenza\b",
        r"\bprodotti\s+freschi\s+in\s+eccedenza\b", r"\baumento\s+quantità\s+pane\b",
        r"\bda\s+verificare\s+con\s+donatori\b",
    ],
    "feedback_e_ringraziamenti": [
        r"\bgrazie\s+(?:per\s+la\s+(?:collaborazione|bellissima|distribuzione)|per\s+l'aiuto|a\s+tutti|a\s+chi|mille|a\s+\[persona\])\b",
        r"\bvi\s+ringrazio\s+ancora\b", r"\bvolevo\s+ringraziarvi\b", r"\bringraziament[oi]\b",
        r"\bvolontari\s+(?:gentilissimi|molto\s+gentili)\b",
        r"\besperienza\s+(?:che\s+arricchisce|umana\s+straordinaria)\b", r"\bgruppo\s+(?:fantastico|affiatato)\b",
        r"\bclima\s+(?:super\s+sereno|tra\s+volontari\s+era\s+bellissimo)\b",
        r"\bpreparazione\s+dei\s+pacchi\s+di\s+natale\b",
        r"\baccoglienza\s+calorosa\b", r"\bambiente\s+accogliente\b", r"\btrasparenza\s+(?:e\s+gentilezza\s+)?rar[ae]\b",
        r"\bimpeccabili\b", r"\bgrande\s+squadra\b", r"\bsabato\s+bellissimo\b", r"\bgran\s+bella\s+mattinata\b",
        r"\bbellissimo\s+sabato\b", r"\bmi\s+hanno\s+fatto\s+sentire\s+utile\b", r"\bsquadra\s+stupenda\b",
        r"\bparte\s+di\s+una\s+famiglia\b", r"\bin\s+due\s+ore\s+erano\s+già\s+nelle\s+borse\b",
        r"\bcolletta\s+(?:chiusa|di\s+oggi\s+record|di\s+ieri\s+andata\s+benissimo|di\s+stamattina\s+andata)\b",
        r"\bservizio\s+(?:serio|puntuale|sempre\s+puntuale)\b", r"\bhanno\s+ritirato\s+60\s+kg\b",
        r"\bpuntuali\s+nel\s+ritiro\b", r"\baccolta\s+con\s+gentilezza\b",
        r"\bfinita\s+tutta\s+in\s+mattinata\b", r"\bnessuno\s+è\s+rimasto\s+senza\s+aiuto\b",
        r"\bbuon\s+rapporto\s+con\s+i\s+volontari\b", r"\bbuona\s+collaborazione\s+con\s+il\s+gruppo\b",
        r"\besito\s+positivo,\s+da\s+replicare\b", r"\buova\s+di\s+pasqua\s+distribuite.*felicissimi\b",
    ],
    "logistica_e_orari": [
        r"\borari(?:o)?\s+(?:di\s+consegna|estivo|ritiro|apertura|esatti|disponibili)\b", r"\bcambio\s+orario\b",
        r"\bfascia\s+serale\b", r"\bchiusur[ae]\s+(?:di\s+agosto|estiva|10-24\s+agosto|di\s+chieri)\b",
        r"\bpunti\s+aperti\s+ad\s+agosto\b", r"\baperture\s+(?:estive|di\s+agosto)\b",
        r"\bchiudono\s+dal\s+10\s+al\s+24\b", r"\bchiusi\s+(?:dal\s+10\s+al\s+24|fino\s+al\s+24)\b",
        r"\bconferma\s+ritiro\b", r"\britiro\s+di\s+domani\s+annullato\b", r"\bguasto\s+al\s+camion\b",
        r"\bcoordinare\s+con\s+voi\s+i\s+punti\b", r"\bpianificazione\s+colletta\b",
        r"\bcoordinamento\s+colletta\b", r"\bcolletta\s+di\s+novembre.*coordinamento\b",
        r"\bspostarne\s+una\s+parte\b", r"\btroppi\s+(?:freschi|panettoni)\b",
        r"\beccedenz[ae]\s+(?:latticini|freschi)\s+a\s+chieri\b", r"\burgente\s+latticini\b",
        r"\bcassette\s+(?:di\s+plastica\s+)?vuote\b", r"\bfini(?:to|amo)\s+(?:in\s+fretta\s+)?la\s+pasta\b",
        r"\bpasta\s+e\s+biscotti\s+finiti\b", r"\bsparita\s+in\s+40\s+minuti\b", r"\bfinisce\s+in\s+30\s+minuti\b",
        r"\bcorti\s+di\s+olio\b", r"\buova\s+di\s+pasqua\s+(?:arrivate|della\s+pasticceria)\b",
        r"\bpanettoni\s+arrivati\b", r"\barrivati\s+i\s+panettoni\b", r"\bsala\s+parrocchiale\s+è\s+occupata\b",
        r"\bspesa\s+a\s+casa\b", r"\bconsegna\s+a\s+domicilio\b", r"\bscaglionare\s+gli\s+(?:ingressi|orari)\b",
        r"\bdistribuire\s+le\s+cassette\s+entro\b", r"\bsmaltita\s+entro\s+mezzogiorno\b",
        r"\bteniamo\s+la\s+verdura\s+dentro\b", r"\bportiamo\s+via\s+tutto\s+entro\s+mezzogiorno\b",
        r"\blocale\s+sembra\s+un\s+po'\s+piccolo\b", r"\bsito\s+andrebbe\s+aggiornato\b",
        r"\btrasferito\s+da\s+chieri\b", r"\bescludano\s+carne\s+di\s+maiale\b", r"\bsenza\s+carne\s+di\s+maiale\b",
        r"\ballergia\b", r"\bintolleranza\s+al\s+lattosio\b", r"\blunga\s+conservazione\b",
        r"\bconsegna\s+mensile\s+concentrata\b", r"\bchiedono\s+più\s+acqua\b",
    ],
}


def assign_initial_category(anonymized_text: str) -> str:
    """Assegna una delle 6 categorie DB in minuscolo sul testo già anonimizzato."""
    text_lower = anonymized_text.lower()
    best_category = "logistica_e_orari"
    best_score = 0
    for category, patterns in CATEGORY_PATTERNS.items():
        score = sum(1 for pat in patterns if re.search(pat, text_lower))
        if score > best_score:
            best_score = score
            best_category = category
    return best_category


def load_anonymized_communications_from_docx(
    docx_path: str | Path,
    include_operator_notes: bool = True,
) -> pd.DataFrame:
    """Estrae tutte le comunicazioni dal Word e le anonimizza immediatamente."""
    docx_file = Path(docx_path)
    if not docx_file.exists():
        raise FileNotFoundError(
            f"File Word non trovato in '{docx_file}'. "
            "Passa il percorso corretto con --docx percorso/file.docx"
        )

    doc = Document(str(docx_file))
    records: list[dict[str, str]] = []
    section: str | None = None
    curr_email: dict | None = None

    def flush_email(em: dict | None) -> None:
        if not em:
            return
        oggetto = anonymize_text(em["oggetto"].strip())
        corpo = anonymize_text(" ".join(em["corpo"]).strip())
        testo_completo = f"Oggetto: {oggetto}. {corpo}" if oggetto else corpo
        records.append({
            "id_messaggio": em["id"],
            "fonte": "email",
            "testo_anonimizzato": testo_completo.strip(),
        })

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue

        style_name = para.style.name if para.style and para.style.name else ""
        if style_name == "Heading 1" or re.match(r"^[1-4]\.\s+", text):
            flush_email(curr_email)
            curr_email = None
            section = text
            continue

        if section is None:
            continue

        if section.startswith("1."):
            if re.match(r"^EMAIL\s+\d+$", text, re.IGNORECASE):
                flush_email(curr_email)
                curr_email = {"id": text, "oggetto": "", "corpo": []}
            elif curr_email is not None:
                text_low = text.lower()
                if text_low.startswith(("data:", "da:", "autore:", "mittente:")):
                    continue
                elif text_low.startswith("oggetto:") and not curr_email["oggetto"]:
                    curr_email["oggetto"] = text.split(":", 1)[1].strip()
                else:
                    curr_email["corpo"].append(text)

        elif section.startswith("2."):
            match = re.match(r"^\[(\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2})\]\s*([^:]+):\s*(.+)$", text)
            if match:
                records.append({
                    "id_messaggio": f"CHAT_{len(records) + 1:03d}",
                    "fonte": "chat_volontari",
                    "testo_anonimizzato": anonymize_text(match.group(3).strip()),
                })

        elif section.startswith("3."):
            if not include_operator_notes or text.startswith("Le note sono riferite"):
                continue
            match = re.match(r"^(\d{2}/\d{2}/\d{4})\s*-\s*(OP\d+)\s*-\s*(B\d+):\s*(.+)$", text)
            if match:
                records.append({
                    "id_messaggio": f"NOTA_{match.group(3)}",
                    "fonte": "nota_operatore",
                    "testo_anonimizzato": anonymize_text(match.group(4).strip()),
                })

        elif section.startswith("4."):
            match = re.match(
                r"^(.+?)\s*\(([^)]+)\)\s*-\s*(\d/\d)\s*-\s*(\d{2}/\d{2}/\d{4})\s*(.+)$",
                text,
                re.DOTALL,
            )
            if match:
                records.append({
                    "id_messaggio": f"REC_{len(records) + 1:03d}",
                    "fonte": "recensione",
                    "testo_anonimizzato": anonymize_text(match.group(5).strip()),
                })

    flush_email(curr_email)
    df = pd.DataFrame(records)
    df["categoria"] = df["testo_anonimizzato"].apply(assign_initial_category)
    df["testo_tfidf"] = df["testo_anonimizzato"].apply(strip_placeholders_for_tfidf)
    return df


def build_tfidf_pipeline() -> Pipeline:
    """Costruisce la pipeline TF-IDF + Logistic Regression bilanciata su testi anonimizzati."""
    return Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
        ("clf", LogisticRegression(C=4.0, class_weight="balanced", max_iter=1000, random_state=42)),
    ])


def verify_no_names_in_vocabulary(pipeline: Pipeline) -> None:
    """Controlla che nessun nome o cognome sia entrato nel vocabolario TF-IDF."""
    vocab: dict[str, int] = pipeline.named_steps["tfidf"].vocabulary_
    forbidden = ITALIAN_FIRST_NAMES | KNOWN_SURNAMES | {"codice_fiscale", "telefono"}
    leaked = sorted(
        term for term in vocab
        if any(token in forbidden for token in term.split())
    )
    if leaked:
        raise AssertionError(
            f"ERRORE PRIVACY: trovati nomi/cognomi nel vocabolario TF-IDF: {leaked}"
        )
    print(f"Verifica privacy vocabolario SUPERATA: 0 nomi/cognomi presenti su {len(vocab)} feature.")


def evaluate_and_train(
    texts: list[str],
    labels: list[str],
    output_path: Path,
) -> None:
    min_samples = min(Counter(labels).values())
    n_splits = max(2, min(5, min_samples))
    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)

    f1_scores: list[float] = []
    y_true_all: list[str] = []
    y_pred_all: list[str] = []

    for train_idx, val_idx in skf.split(texts, labels):
        X_tr = [texts[i] for i in train_idx]
        y_tr = [labels[i] for i in train_idx]
        X_val = [texts[i] for i in val_idx]
        y_val = [labels[i] for i in val_idx]

        fold_pipeline = build_tfidf_pipeline()
        fold_pipeline.fit(X_tr, y_tr)
        preds = fold_pipeline.predict(X_val)

        f1_scores.append(f1_score(y_val, preds, average="macro"))
        y_true_all.extend(y_val)
        y_pred_all.extend(preds)

    metrics = {
        "n_samples": len(texts),
        "n_folds": n_splits,
        "f1_macro_tfidf": round(float(np.mean(f1_scores)), 4),
    }

    print(f"Messaggi anonimizzati usati per il training : {metrics['n_samples']}")
    print(f"F1 Macro TF-IDF ({n_splits}-fold CV)                : {metrics['f1_macro_tfidf']}\n")
    print(classification_report(y_true_all, y_pred_all, zero_division=0))

    final_pipeline = build_tfidf_pipeline()
    final_pipeline.fit(texts, labels)
    verify_no_names_in_vocabulary(final_pipeline)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "model_type": "tfidf_logreg",
            "model_version": MODEL_VERSION,
            "pipeline": final_pipeline,
            "classes": [str(c) for c in final_pipeline.classes_],
            "cv_metrics": metrics,
        },
        output_path,
    )
    print(f"Pesi anonimizzati salvati in: {output_path} (versione: {MODEL_VERSION})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Riaddestra il classificatore TF-IDF su testi anonimizzati.")
    parser.add_argument("--docx", type=str, default=str(DEFAULT_DOCX_PATH), help="Percorso al file Word storico")
    parser.add_argument("--exclude-notes", action="store_true", help="Esclude le note operatore dal training")
    parser.add_argument("--output", type=str, default=str(DEFAULT_WEIGHTS_PATH), help="File .joblib di output")
    args = parser.parse_args()

    df_data = load_anonymized_communications_from_docx(
        args.docx,
        include_operator_notes=not args.exclude_notes,
    )
    print("Distribuzione categorie (minuscolo DB):\n", df_data["categoria"].value_counts().to_string(), "\n")

    evaluate_and_train(
        texts=df_data["testo_tfidf"].astype(str).tolist(),
        labels=df_data["categoria"].astype(str).tolist(),
        output_path=Path(args.output),
    )
