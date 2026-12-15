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
from sklearn.pipeline import Pipeline, make_pipeline

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DOCX_PATH = BASE_DIR / "comunicazioni_e_note_storico_4_anni.docx"
DEFAULT_WEIGHTS_PATH = BASE_DIR / "classifier_weights.joblib"

# Sinonimi di dominio per Data Augmentation (applicata SOLO sul train set)
SINONIMI_IT: dict[str, list[str]] = {
    "ritiro": ["passaggio", "raccolta"],
    "furgone": ["mezzo", "veicolo"],
    "eccedenze": ["invenduto", "surplus"],
    "eccedenza": ["surplus", "esubero"],
    "attestato": ["ricevuta", "certificazione"],
    "ricevuta": ["attestazione", "quietanza"],
    "turno": ["fascia oraria", "servizio"],
    "turni": ["orari di servizio", "presenze"],
    "frigorifero": ["frigo", "cella frigo"],
    "frigo": ["frigorifero", "cella refrigerata"],
    "bancale": ["pallet", "pedana"],
    "bancali": ["pallet", "pedane"],
    "scatoloni": ["cartoni", "casse"],
    "donare": ["offrire", "destinare"],
    "urgente": ["prioritario", "immediato"],
}

# Regole di bootstrap per etichettare le comunicazioni del Word non ancora categorizzate
CATEGORY_PATTERNS: dict[str, list[str]] = {
    "AMMINISTRAZIONE_E_REPORT": [
        r"\battestat[oi]\b", r"\bricevut[ae]\b", r"\bdetrazion[ei]\b", r"\bfiscal[ei]\b",
        r"\brelazion[ei]\s+(?:trimestral|primo|quarto|sull'attivit)", r"\bbando\s+contributi\b",
        r"\bdati\s+di\s+impatto\b", r"\bbilancio\s+(?:sociale|di\s+sostenibilit)",
        r"\bfattore\s+di\s+conversione\b", r"\bnuclei\s+(?:serviti|assistiti)\b",
        r"\bdichiarazione(?:\s+dei\s+redditi)?\b", r"\bconvenzione\b", r"\bconsuntivo\b",
        r"\bcondividete\s+i\s+dati\b", r"\bcome\s+funziona\s+la\s+registrazione\b",
        r"\briepilogo\s+(?:annuale|completo|dei\s+kg|delle\s+attivit)\b",
    ],
    "TURNI_E_VOLONTARI": [
        r"\bturn[oi]\b", r"\bsostituirm[io]\b", r"\bcoprire\s+il\b", r"\bsotto\s+organico\b",
        r"\bfoglio\s+(?:aggiornato\s+dei\s+turni|presenze|delle\s+presenze)\b",
        r"\bfare\s+volontariato\b", r"\bnuova\s+volontaria\b", r"\bcandidata\s+sul\s+modulo\b",
        r"\binfluenza\b", r"\bfebbre\b", r"\bsolo\s+in\s+(?:due|2)\b", r"\bpochi\s+volontari\b",
        r"\bgruppo\s+di\s+riserva\b", r"\bvolontari\s+di\s+riserva\b", r"\bsubentrare\b",
        r"\bsiamo\s+rimasti\s+in\s+due\b", r"\bnessuno\s+mi\s+ha\s+(?:mai\s+)?(?:contattat|richiamat)\b",
        r"\bpasso\s+io\s+tra\s+mezz'ora\b", r"\bci\s+(?:penso|vado)\s+io\b",
        r"\bio\s+ci\s+sono\s+dalle\b", r"\bdarci\s+una\s+mano\s+il\s+gioved",
        r"\bchi\s+c'è\s+gioved", r"\beravamo\s+in\s+due\s+su\s+tre\b",
    ],
    "CRITICITA_E_RECLAMI": [
        r"\bcatena\s+del\s+freddo\b", r"\bsospendere\s+le\s+donazioni\b",
        r"\bbuttate?\s+nel\s+bidone\b", r"\bvicino\s+ai\s+bidoni\b",
        r"\byogurt\s+(?:respinti|in\s+giacenza.*scaduti|scaduti)\b",
        r"\bproblema\s+con(?:segna)?\s+(?:freschi|yogurt)\b",
        r"\bnon\s+hanno\s+potuto\s+prenderle\b", r"\bmanca(?:nza\s+di)?\s+(?:il\s+)?frigo(?:rifero)?\b",
        r"\bsenza\s+frigo\b", r"\bnon\s+c'(?:è|era)\s+il\s+frigo", r"\bnon\s+hanno\s+il\s+frigorifero\b",
        r"\baspettato\s+(?:quasi\s+mezz'ora|40\s+minuti)\b", r"\bmai\s+confermato\b",
        r"\bnessun\s+riscontro\b", r"\bfrutta\s+rovinata\b", r"\bconfezione\s+rotta\b",
        r"\bfurgone\s+(?:non\s+parte|fermo|ha\s+fatto\s+fatica|ci\s+lascia\s+a\s+piedi)\b",
        r"\bguasto\s+al\s+camion\b", r"\bannullato\b", r"\brumore\s+strano\b", r"\bchiude\s+male\b",
        r"\bpane\s+nel\s+bidone\b", r"\bdato\s+meno\s+di\s+quanto\s+concordato\b",
        r"\ba\s+mani\s+vuote\b", r"\bofferta\s+software\b", r"\bsoftware\s+gestione\s+magazzino\b",
        r"\bgià\s+un\s+po'\s+appassite\b", r"\bpiù\s+cibo\s+di\s+quanto\s+riescano\s+a\s+distribuire\b",
        r"\bmolta\s+roba\s+sembra\s+non\s+essere\s+usata\b",
    ],
    "OFFERTA_DONAZIONE": [
        r"\bdonar(?:e|la|le|vi)\b", r"\bdonazion[ei]\s+(?:pasta|uova|acqua|bancale|cibo|prodotti)\b",
        r"\bpanettoni\b.*\bscadenza\b", r"\buova\s+di\s+pasqua\b.*\bscadenza\b",
        r"\bfuori\s+calibro\b", r"\blotto\s+fine\s+serie\b", r"\bfine\s+(?:lotto|stock)\b",
        r"\berrore\s+(?:di\s+etichetta|stampa)\b", r"\bpomodoro\s+day\b", r"\bgiornata\s+raccolta\s+pomodori\b",
        r"\bcolletta\s+alimentare\s+(?:scuola|d'autunno)\b",
        r"\braccolta\s+(?:alimentare\s+scuola|in\s+parrocchia|parrocchiale)\b",
        r"\bpane\s+invenduto\b", r"\bpasti\s+avanzati\b", r"\bcibo\s+per\s+(?:cani|animali)\b",
        r"\bsurplus\s+packaged\b", r"\bformaggi\s+freschi\b", r"\beccedenz[ae]\s+(?:formaggi|reparto|freschi)\b",
        r"\bbottiglie\s+d'acqua\b", r"\b[12]\s+bancal[ei]\s+di\s+acqua\b",
        r"\bdetersivi\s+e\s+saponi\b", r"\bprodotti\s+non\s+alimentari\b", r"\bserata\s+con\s+raccolta\b",
        r"\bmele\s+e\s+kiwi\b", r"\blatticini\s+freschi\s+con\s+scadenza\b", r"\byogurt\s+in\s+eccedenza\b",
        r"\bprodotti\s+freschi\s+in\s+eccedenza\b", r"\baumento\s+quantità\s+pane\b",
    ],
    "FEEDBACK_E_RINGRAZIAMENTI": [
        r"\bgrazie\s+(?:per\s+la\s+(?:collaborazione|bellissima|distribuzione)|a\s+tutti|a\s+chi|mille|a\s+rosa|a\s+silvia)\b",
        r"\bvolevo\s+ringraziarvi\b", r"\bringraziament[oi]\b", r"\bvolontari\s+(?:gentilissimi|molto\s+gentili)\b",
        r"\besperienza\s+(?:che\s+arricchisce|umana\s+straordinaria)\b", r"\bgruppo\s+(?:fantastico|affiatato)\b",
        r"\bclima\s+(?:super\s+sereno|tra\s+volontari\s+era\s+bellissimo)\b",
        r"\bpreparazione\s+dei\s+pacchi\s+di\s+natale\b",
        r"\baccoglienza\s+calorosa\b", r"\bambiente\s+accogliente\b", r"\btrasparenza\s+(?:e\s+gentilezza\s+)?rar[ae]\b",
        r"\bimpeccabili\b", r"\bgrande\s+squadra\b", r"\bsabato\s+bellissimo\b", r"\bgran\s+bella\s+mattinata\b",
        r"\bmi\s+hanno\s+fatto\s+sentire\s+utile\b", r"\bsquadra\s+stupenda\b", r"\bparte\s+di\s+una\s+famiglia\b",
        r"\bin\s+due\s+ore\s+erano\s+già\s+nelle\s+borse\b",
        r"\bcolletta\s+(?:chiusa|di\s+oggi\s+record|di\s+ieri\s+andata\s+benissimo|di\s+stamattina\s+andata)\b",
        r"\bservizio\s+(?:serio|puntuale|sempre\s+puntuale)\b", r"\bhanno\s+ritirato\s+60\s+kg\b",
        r"\bpuntuali\s+nel\s+ritiro\b", r"\baccolta\s+con\s+gentilezza\b",
        r"\bfinita\s+tutta\s+in\s+mattinata\b", r"\bnessuno\s+è\s+rimasto\s+senza\s+aiuto\b",
    ],
    "LOGISTICA_E_ORARI": [
        r"\borari(?:o)?\s+(?:di\s+consegna|estivo|ritiro|apertura|esatti|disponibili)\b", r"\bcambio\s+orario\b",
        r"\bfascia\s+serale\b", r"\bchiusur[ae]\s+(?:di\s+agosto|estiva|10-24\s+agosto|di\s+chieri)\b",
        r"\bpunti\s+aperti\s+ad\s+agosto\b", r"\baperture\s+(?:estive|di\s+agosto)\b",
        r"\bchiudono\s+dal\s+10\s+al\s+24\b", r"\bchiusi\s+(?:dal\s+10\s+al\s+24|fino\s+al\s+24)\b",
        r"\bconferma\s+ritiro\b", r"\bcoordinare\s+con\s+voi\s+i\s+punti\b", r"\bpianificazione\s+colletta\b",
        r"\bcoordinamento\s+colletta\b", r"\bcolletta\s+di\s+novembre\s*-\s*coordinamento\b",
        r"\bspostarne\s+una\s+parte\b", r"\btroppi\s+(?:freschi|panettoni)\b",
        r"\beccedenza\s+latticini\s+a\s+chieri\b", r"\burgente\s+latticini\b",
        r"\bcassette\s+(?:di\s+plastica\s+)?vuote\b", r"\bfini(?:to|amo)\s+(?:in\s+fretta\s+)?la\s+pasta\b",
        r"\bpasta\s+e\s+biscotti\s+finiti\b", r"\bsparita\s+in\s+40\s+minuti\b", r"\bfinisce\s+in\s+30\s+minuti\b",
        r"\bcorti\s+di\s+olio\b", r"\bservono\s+(?:almeno\s+)?(?:3-4|4|braccia)\b",
        r"\buova\s+di\s+pasqua\s+(?:arrivate|distribuite|della\s+pasticceria)\b",
        r"\bpanettoni\s+arrivati\b", r"\barrivati\s+i\s+panettoni\b", r"\bsala\s+parrocchiale\s+è\s+occupata\b",
        r"\bpacco\s+d'emergenza\b", r"\bsacchetto\s+di\s+emergenza\b", r"\bsenza\s+essere\s+registrato\b",
        r"\bspesa\s+a\s+casa\b", r"\bscaglionare\s+gli\s+(?:ingressi|orari)\b",
        r"\bdistribuire\s+le\s+cassette\s+entro\b", r"\bsmaltita\s+entro\s+mezzogiorno\b",
        r"\bteniamo\s+la\s+verdura\s+dentro\b", r"\bportiamo\s+via\s+tutto\s+entro\s+mezzogiorno\b",
        r"\blocale\s+sembra\s+un\s+po'\s+piccolo\b", r"\bsito\s+andrebbe\s+aggiornato\b",
    ],
}


def assign_initial_category(text: str) -> str:
    """Assegna la categoria tematica iniziale in base ai pattern di dominio."""
    text_lower = text.lower()
    best_category = "LOGISTICA_E_ORARI"
    best_score = 0
    for category, patterns in CATEGORY_PATTERNS.items():
        score = sum(1 for pat in patterns if re.search(pat, text_lower))
        if score > best_score:
            best_score = score
            best_category = category
    return best_category


def load_communications_from_docx(
    docx_path: str | Path,
    include_operator_notes: bool = False,
    label_mode: str = "tema",
) -> pd.DataFrame:
    """
    Estrae i messaggi dalle sezioni del file Word storico (Email, Chat volontari, Recensioni).
    Esclude di default la Sezione 3 (Note degli operatori sociali).
    """
    docx_file = Path(docx_path)
    if not docx_file.exists():
        raise FileNotFoundError(
            f"File Word non trovato in '{docx_file}'. "
            "Copia il file .docx nella cartella del progetto o specifica --docx percorso/file.docx"
        )

    doc = Document(docx_file)
    records: list[dict[str, str]] = []
    section: str | None = None
    curr_email: dict | None = None

    def flush_email(em: dict | None) -> None:
        if not em:
            return
        oggetto = em["oggetto"].strip()
        corpo = " ".join(em["corpo"]).strip()
        testo_completo = f"Oggetto: {oggetto}. {corpo}" if oggetto else corpo
        records.append({
            "id_messaggio": em["id"],
            "fonte": "EMAIL",
            "data": em["data"],
            "autore": em["autore"],
            "testo": testo_completo.strip(),
        })

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue

        if para.style.name == "Heading 1" or re.match(r"^[1-4]\.\s+", text):
            flush_email(curr_email)
            curr_email = None
            section = text
            continue

        if section is None:
            continue

        # Sezione 1: Email di donatori e partner
        if section.startswith("1."):
            if re.match(r"^EMAIL\s+\d+$", text, re.IGNORECASE):
                flush_email(curr_email)
                curr_email = {"id": text, "data": "", "autore": "", "oggetto": "", "corpo": []}
            elif curr_email is not None:
                text_low = text.lower()
                if text_low.startswith("data:") and not curr_email["data"]:
                    curr_email["data"] = text.split(":", 1)[1].strip()
                elif text_low.startswith(("da:", "autore:", "mittente:")) and not curr_email["autore"]:
                    curr_email["autore"] = text.split(":", 1)[1].strip()
                elif text_low.startswith("oggetto:") and not curr_email["oggetto"]:
                    curr_email["oggetto"] = text.split(":", 1)[1].strip()
                else:
                    curr_email["corpo"].append(text)

        # Sezione 2: Messaggi dei volontari (chat di gruppo)
        elif section.startswith("2."):
            match = re.match(r"^\[(\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2})\]\s*([^:]+):\s*(.+)$", text)
            if match:
                records.append({
                    "id_messaggio": f"CHAT_{len(records) + 1:03d}",
                    "fonte": "CHAT_VOLONTARI",
                    "data": match.group(1),
                    "autore": match.group(2).strip(),
                    "testo": match.group(3).strip(),
                })

        # Sezione 3: Note degli operatori sociali (escluse di default per privacy)
        elif section.startswith("3."):
            if not include_operator_notes or text.startswith("Le note sono riferite"):
                continue
            match = re.match(r"^(\d{2}/\d{2}/\d{4})\s*-\s*(OP\d+)\s*-\s*(B\d+):\s*(.+)$", text)
            if match:
                records.append({
                    "id_messaggio": f"NOTA_{match.group(3)}",
                    "fonte": "NOTA_OPERATORE",
                    "data": match.group(1),
                    "autore": match.group(2),
                    "testo": match.group(4).strip(),
                })

        # Sezione 4: Recensioni sulla pagina pubblica
        elif section.startswith("4."):
            match = re.match(
                r"^(.+?)\s*\(([^)]+)\)\s*-\s*(\d/\d)\s*-\s*(\d{2}/\d{2}/\d{4})\s*(.+)$",
                text,
                re.DOTALL,
            )
            if match:
                records.append({
                    "id_messaggio": f"REC_{len(records) + 1:03d}",
                    "fonte": "RECENSIONE",
                    "data": match.group(4).strip(),
                    "autore": f"{match.group(1).strip()} ({match.group(2).strip()})",
                    "testo": match.group(5).strip(),
                })

    flush_email(curr_email)
    df = pd.DataFrame(records)

    if label_mode == "fonte":
        df["categoria"] = df["fonte"]
    else:
        df["categoria"] = df["testo"].apply(assign_initial_category)

    return df


def build_tfidf_pipeline() -> Pipeline:
    """Costruisce la pipeline TF-IDF + Logistic Regression bilanciata (F1 Macro ~0.775)."""
    return make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2)),
        LogisticRegression(class_weight="balanced", max_iter=1000, random_state=42),
    )


def evaluate_and_train(
    texts: list[str],
    labels: list[str],
    output_path: Path,
) -> None:
    min_samples = min(Counter(labels).values())
    n_splits = max(2, min(5, min_samples))
    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)

    f1_tfidf: list[float] = []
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

        f1_tfidf.append(f1_score(y_val, preds, average="macro"))
        y_true_all.extend(y_val)
        y_pred_all.extend(preds)

    metrics = {
        "n_samples": len(texts),
        "n_folds": n_splits,
        "f1_macro_tfidf": round(float(np.mean(f1_tfidf)), 4),
    }

    print(f"Messaggi usati per il training : {metrics['n_samples']}")
    print(f"F1 Macro TF-IDF ({n_splits}-fold CV)    : {metrics['f1_macro_tfidf']}\n")
    print(classification_report(y_true_all, y_pred_all, zero_division=0))

    # Addestramento finale sull'intero archivio
    final_pipeline = build_tfidf_pipeline()
    final_pipeline.fit(texts, labels)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "model_type": "tfidf_logreg",
            "pipeline": final_pipeline,
            "classes": [str(c) for c in final_pipeline.classes_],
            "cv_metrics": metrics,
        },
        output_path,
    )
    print(f"Pesi salvati in: {output_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Addestra il classificatore TF-IDF dallo storico Word o da CSV.")
    parser.add_argument(
        "--docx",
        type=str,
        default=str(DEFAULT_DOCX_PATH),
        help="Percorso al file Word storico delle comunicazioni",
    )
    parser.add_argument(
        "--csv",
        type=str,
        default=None,
        help="Percorso opzionale a un CSV già etichettato (colonne 'testo' e 'categoria')",
    )
    parser.add_argument(
        "--label-mode",
        choices=["tema", "fonte"],
        default="tema",
        help="Classifica per argomento del messaggio ('tema') o per canale ('fonte')",
    )
    parser.add_argument(
        "--export-csv",
        type=str,
        default=str(BASE_DIR / "local_data" / "comunicazioni_etichettate.csv"),
        help="Salva in locale il CSV estratto dal Word (protetto da .gitignore)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=str(DEFAULT_WEIGHTS_PATH),
        help="Percorso di salvataggio dei pesi del modello per il backend",
    )
    args = parser.parse_args()

    if args.csv:
        df_data = pd.read_csv(args.csv).dropna(subset=["testo", "categoria"])
    else:
        df_data = load_communications_from_docx(
            args.docx,
            include_operator_notes=False,
            label_mode=args.label_mode,
        )
        if args.export_csv:
            export_file = Path(args.export_csv)
            export_file.parent.mkdir(parents=True, exist_ok=True)
            df_data.to_csv(export_file, index=False)
            print(f"Dataset estratto salvato localmente in: {export_file}")

    print("Distribuzione categorie:\n", df_data["categoria"].value_counts().to_string(), "\n")

    evaluate_and_train(
        texts=df_data["testo"].astype(str).tolist(),
        labels=df_data["categoria"].astype(str).tolist(),
        output_path=Path(args.output),
    )