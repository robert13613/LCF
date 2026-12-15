from __future__ import annotations

import argparse
import csv
import io
import logging
import math
from collections.abc import Mapping, Sequence
from pathlib import Path
import re
from typing import Any, BinaryIO, Literal, TypedDict

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DOCX_PATH = BASE_DIR / "esempi_recensioni_anonimizzate.docx"
DEFAULT_CSV_OUT = BASE_DIR / "local_data" / "messaggi_con_sentiment.csv"

CLASSI_ORDINATE: list[str] = ["negativo", "neutro", "positivo"]
DEFAULT_HF_MODEL = "neuraly/bert-base-italian-cased-sentiment"
DEFAULT_CONFIDENCE_THRESHOLD = 0.55

SentimentLabel = Literal["negativo", "neutro", "positivo"]
BackendMode = Literal["lexical", "huggingface"]
DocxInput = str | Path | bytes | BinaryIO

# Lessico base del notebook Colab arricchito con flessioni morfologiche e termini di dominio (Buby Solidale)
PAROLE_POSITIVE_COLAB: set[str] = {
    "ottimo", "ottima", "eccellente", "perfetto", "perfetta", "grazie",
    "veloce", "rapido", "rapida", "gentile", "gentili", "disponibile",
    "disponibili", "risolto", "soddisfatto", "soddisfatta", "consiglio",
    "consigliato", "efficiente", "chiaro", "buono", "buona", "puntuale",
    "bravi", "complimenti", "utile", "preciso", "precisi",
}

PAROLE_NEGATIVE_COLAB: set[str] = {
    "pessimo", "pessima", "lento", "lenta", "ritardo", "problema", "problemi",
    "errore", "errori", "rotto", "guasto", "inutile", "vergogna", "truffa",
    "scortese", "maleducato", "impossibile", "deluso", "delusa", "male",
    "insoddisfatto", "insoddisfatta", "sbagliato", "peggiore", "disservizio",
    "reclamo", "rimborso", "assurdo", "incapaci", "attesa",
}

PAROLE_POSITIVE: set[str] = PAROLE_POSITIVE_COLAB | {
    "ottimi", "ottime", "eccellenti", "perfetti", "perfette",
    "veloci", "rapidi", "rapide", "gentilissimo", "gentilissima",
    "gentilissimi", "gentilissime", "disponibilissimo", "disponibilissimi",
    "risolta", "risolti", "risolte", "soddisfatti", "soddisfatte",
    "consigliata", "consigliatissimo", "efficienti", "chiara", "chiari", "chiare", "chiarezza",
    "buoni", "buone", "puntuali", "bravo", "brava", "brave",
    "bravissimo", "bravissima", "bravissimi", "bravissime",
    "utili", "precisa", "precise", "accogliente", "accoglienti", "accoglienza",
    "accolto", "accolta", "accolti", "accolte", "cordiale", "cordiali",
    "impeccabile", "impeccabili", "fantastico", "fantastica", "fantastici",
    "meraviglioso", "meravigliosa", "ringrazio", "ringraziamo",
    "ringraziamento", "ringraziarci",
    "grato", "grata", "grati", "ordinate", "ordinato", "organizzato", "organizzati",
    "collaborazione", "solidarietà", "sorriso",
    "pulito", "pulita", "serietà", "serio", "seria", "umanità", "umano", "umana",
    "bellissima", "bellissimo", "bello", "bella", "bel",
    "piacere", "contento", "contenta", "contenti", "felice", "felici",
    "prezioso", "preziosa", "preziosi", "calorosa", "caloroso",
    "apprezzato", "apprezzata", "enorme", "entusiasmo",
    "stupenda", "stupendo", "straordinaria", "straordinario",
    "trasparenza", "gentilezza", "magico", "magica",
    "aiutate", "aiutati", "importante",
}

PAROLE_NEGATIVE: set[str] = PAROLE_NEGATIVE_COLAB | {
    "pessimi", "pessime", "lenti", "lente", "ritardi",
    "rotta", "rotti", "rotte", "guasti", "inutili",
    "vergognoso", "vergognosa", "scortesi", "maleducata", "maleducati", "maleducate",
    "delusi", "deluse", "deludente", "deludenti",
    "insoddisfatti", "insoddisfatte", "sbagliata", "sbagliati", "sbagliate",
    "peggiori", "disservizi", "reclami", "assurda", "assurdi", "incapace",
    "disorganizzazione", "disorganizzato", "disorganizzata", "disorganizzati",
    "caos", "confusione", "spreco", "sprecato", "sprecata", "buttato", "buttati",
    "rovinata", "rovinato", "rovinati", "rovinate",
    "avariato", "avariata", "avariati", "avariate",
    "scaduto", "scaduta", "scaduti", "scadute", "scada",
    "rifiutato", "rifiutata", "rifiutati", "inaccettabile",
    "lamentela", "lamentele", "grave", "gravi",
    "fila", "coda", "code", "lunghissime", "chiuso", "chiusa", "chiusure",
    "sporco", "sporca", "mancanza", "disagio", "difficoltà", "scomodo", "scomoda",
    "peccato", "nessuno", "nessuna", "ignorato", "ignorata", "dimenticato", "dimenticata",
    "fatica", "faticosa", "scoperti", "scoperte", "scoperto",
}

# Espressioni di due parole (bigrammi) tipiche delle recensioni Buby Solidale
BIGRAMMI_POSITIVI: set[tuple[str, str]] = {
    ("tutto", "bene"),
    ("fa", "differenza"),
    ("pochissimo", "tempo"),
    ("lavoro", "enorme"),
    ("grande", "squadra"),
    ("una", "festa"),
    ("una", "famiglia"),
    ("salvare", "spreco"),
    ("dallo", "spreco"),
}

BIGRAMMI_NEGATIVI: set[tuple[str, str]] = {
    ("turni", "scoperti"),
    ("turno", "scoperto"),
    ("a", "piedi"),
    ("troppi", "pochi"),
    ("a", "malapena"),
    ("senza", "nemmeno"),
    ("mai", "ricevuta"),
    ("mai", "ricevuto"),
    ("rivolgere", "altrove"),
    ("manca", "frigo"),
    ("mancanza", "frigorifero"),
}

NEGAZIONI: set[str] = {
    "non", "mica", "neanche", "nemmeno", "senza", "neppure",
    "né", "mai", "nulla", "niente",
}

ARTICOLI_PREPOSIZIONI_STOP: set[str] = {
    "la", "il", "lo", "i", "gli", "le", "un", "una",
    "di", "del", "della", "dello", "al", "alla", "ai", "alle",
}

PAROLE_SUGGERIMENTO: set[str] = {
    "forse", "ridurrebbe", "piacerebbe", "potrebbe", "sarebbe", "andrebbero",
}

RINFORZI_GRAZIE: set[str] = {
    "mille", "infinite", "davvero", "tante", "molto", "cuore", "sempre", "ancora",
}

RISOLUZIONI_POSITIVE: set[str] = {"risolto", "risolta", "risolti", "risolte"}
PROBLEMI_RISOLVIBILI: set[str] = {"problema", "problemi", "errore", "errori", "guasto", "guasti"}

MAPPA_ETICHETTE_HF: dict[str, SentimentLabel] = {
    "negative": "negativo",
    "neutral": "neutro",
    "positive": "positivo",
    "negativo": "negativo",
    "neutro": "neutro",
    "positivo": "positivo",
    "label_0": "negativo",
    "label_1": "neutro",
    "label_2": "positivo",
}

PLACEHOLDER_ASTERISCHI_RE = re.compile(r"\*{2,}")
TAG_ANONIMIZZATO_RE = re.compile(r"\[[A-Za-z0-9_]+\]")
CONTRAST_RE = re.compile(r"\b(?:ma|però|tuttavia|anche\s+se|unica\s+nota|unico\s+neo)\b")
CLAUSE_SPLIT_RE = re.compile(r"[.,;:!?()\n]+|\b(?:ma|però|tuttavia|mentre|eppure|anche\s+se)\b")
TOKEN_RE = re.compile(r"\b[a-zàèéìòù']+\b")

PARAGRAFO_VOTO_PREFIX_RE = re.compile(
    r"^(?:\[?\s*(?:voto|stelle|rating)\s*[:=-]?\s*([1-5](?:[.,]\d+)?)\s*\]?[:\s-]+)(.+)$",
    re.IGNORECASE,
)
RECENSIONE_INLINE_RE = re.compile(
    r"^(?:[A-ZÀ-Ü\[][^\n]{1,80}?)\s*[-–—]\s*"
    r"(?:(?P<v1>[1-5](?:[.,]\d+)?)\s*/\s*5|(?P<v2>[1-5])\s*stelle)"
    r"\s*[-–—]\s*\d{1,2}/\d{1,2}/\d{2,4}(?:\s*(?:[-–—:]\s*|\s+)(?P<testo>.+))?$",
    re.IGNORECASE,
)


class SentimentResult(TypedDict):
    sentiment: SentimentLabel
    confidenza: float


class ReviewRecord(TypedDict):
    id_messaggio: str
    testo_anonimizzato: str
    voto_recensione: float | None
    sentiment_reale: SentimentLabel | None


class EvaluationReport(TypedDict):
    metodo: str
    n_messaggi_totali: int
    n_recensioni_votate: int
    recensioni_concordi: int
    percentuale_accordo: float
    inversioni_gravi: int
    matrice_confusione: dict[str, dict[str, int]]


def normalizza_segnaposto(testo: str | None) -> str:
    """Converte sequenze di asterischi (es. ***) nel tag standard [DATO_NASCOSTO]."""
    if testo is None or (isinstance(testo, float) and math.isnan(testo)):
        return ""
    return PLACEHOLDER_ASTERISCHI_RE.sub("[DATO_NASCOSTO]", str(testo)).strip()


def mappa_voto_a_sentiment(voto: float | int | None) -> SentimentLabel | None:
    """Converte un voto su scala 1-5 nelle tre classi target ('negativo', 'neutro', 'positivo')."""
    if voto is None or (isinstance(voto, float) and math.isnan(voto)):
        return None
    val = float(voto)
    if val <= 2.0:
        return "negativo"
    if val < 4.0:
        return "neutro"
    return "positivo"


def predici_baseline(testo: str) -> SentimentLabel:
    """Funzione compatibile col notebook Colab: restituisce l'etichetta di sentiment lessicale."""
    return _score_lexical(testo)[0]


def _score_lexical(testo: str) -> tuple[SentimentLabel, float]:
    """
    Valuta il sentiment combinando lessico morfologico, bigrammi di dominio,
    gestione locale delle negazioni e bilanciamento delle clausole avversative ('ma', 'anche se').
    """
    cleaned = normalizza_segnaposto(testo)
    if not cleaned:
        return "neutro", 0.0

    has_exclamation = "!" in cleaned
    text_no_tags = TAG_ANONIMIZZATO_RE.sub(" ", cleaned.lower())
    has_contrast = bool(CONTRAST_RE.search(text_no_tags))
    clauses = CLAUSE_SPLIT_RE.split(text_no_tags)

    pos_pts = 0.0
    neg_pts = 0.0
    hits = 0

    for clause in clauses:
        tokens = TOKEN_RE.findall(clause)
        if not tokens:
            continue

        # Bigrammi sia diretti sia saltando articoli/preposizioni (es. "fa la differenza" -> ("fa", "differenza"))
        raw_bigrams = set(zip(tokens, tokens[1:]))
        content_tokens = [w for w in tokens if w not in ARTICOLI_PREPOSIZIONI_STOP]
        content_bigrams = set(zip(content_tokens, content_tokens[1:]))
        all_bigrams = raw_bigrams | content_bigrams

        for bg in all_bigrams:
            if bg in BIGRAMMI_POSITIVI:
                pos_pts += 1.5
                hits += 1
            elif bg in BIGRAMMI_NEGATIVI:
                neg_pts += 1.5
                hits += 1

        clause_has_resolution = any(t in RISOLUZIONI_POSITIVE for t in tokens)
        is_suggestion = any(t in PAROLE_SUGGERIMENTO for t in tokens)

        for i, token in enumerate(tokens):
            finestra_precedente = tokens[max(0, i - 3) : i]
            if "e" in finestra_precedente and "né" not in finestra_precedente:
                last_e = len(finestra_precedente) - 1 - finestra_precedente[::-1].index("e")
                finestra_precedente = finestra_precedente[last_e + 1 :]

            negato = any(neg in NEGAZIONI for neg in finestra_precedente)

            if token == "grazie":
                hits += 1
                vicini = set(tokens[max(0, i - 1) : min(len(tokens), i + 3)])
                rinforzato = bool(vicini & RINFORZI_GRAZIE) or has_exclamation or i < len(tokens) - 1
                peso_grazie = 1.0 if rinforzato else 0.5
                if negato:
                    neg_pts += 0.5
                else:
                    pos_pts += peso_grazie
            elif token in PAROLE_POSITIVE:
                hits += 1
                if negato:
                    neg_pts += 1.0
                elif token in RISOLUZIONI_POSITIVE:
                    ha_problema_vicino = any(t in PROBLEMI_RISOLVIBILI for t in tokens)
                    pos_pts += 1.75 if ha_problema_vicino else 1.0
                else:
                    pos_pts += 0.5 if is_suggestion else 1.0
            elif token in PAROLE_NEGATIVE:
                # Esclude falsi negativi in domande ipotetiche o suggerimenti costruttivi
                if token in {"spreco", "sprecato"} and ("salvare" in tokens or "piacerebbe" in tokens):
                    continue
                if token == "attesa" and "ridurrebbe" in tokens:
                    continue
                if token == "nessuno" and "aiuto" in tokens:
                    pos_pts += 0.5
                    hits += 1
                    continue

                hits += 1
                if token in PROBLEMI_RISOLVIBILI and clause_has_resolution and not negato:
                    neg_pts += 0.5
                elif negato:
                    # In italiano "non c'era nessuno" / "senza nessuno" rafforza la negazione
                    if token in {"nessuno", "nessuna"}:
                        neg_pts += 1.2
                    else:
                        pos_pts += 0.4
                else:
                    neg_pts += 1.0

    net = pos_pts - neg_pts

    # Nelle recensioni miste (es. 3 stelle con "ma" / "anche se" e segnali opposti bilanciati) assegna 'neutro'
    if has_contrast and pos_pts > 0 and neg_pts > 0 and abs(net) < 1.5:
        label: SentimentLabel = "neutro"
    elif net > 0.6:
        label = "positivo"
    elif net < -0.6:
        label = "negativo"
    else:
        label = "neutro"

    confidenza = min(
        0.98,
        0.55 + 0.12 * abs(net) + (0.05 if hits == 0 and label == "neutro" else 0.0),
    )
    return label, round(float(confidenza), 4)


class MessageSentimentService:
    """
    Servizio di analisi del sentiment ('negativo', 'neutro', 'positivo') per il Backend.
    Da istanziare UNA SOLA VOLTA all'avvio dell'applicazione.

    - backend="lexical" (predefinito): leggero, istantaneo e senza PyTorch, ideale per il server backend.
    - backend="huggingface": carica la pipeline Transformers (neuraly/bert-base-italian-cased-sentiment)
      con soglia di confidenza (default 0.55), richiedendo 'torch' e 'transformers' installati.
    """

    def __init__(
        self,
        backend: BackendMode = "lexical",
        model_name: str = DEFAULT_HF_MODEL,
        confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
    ) -> None:
        if backend not in ("lexical", "huggingface"):
            raise ValueError(f"Backend non valido '{backend}'. Usa 'lexical' oppure 'huggingface'.")

        self.backend: BackendMode = backend
        self.model_name = model_name
        self.confidence_threshold = confidence_threshold
        self._hf_pipeline: Any = None

        if self.backend == "huggingface":
            self._init_hf_pipeline()

    def _init_hf_pipeline(self) -> None:
        try:
            import torch
            from transformers import pipeline
        except ImportError as exc:
            raise RuntimeError(
                "Per usare backend='huggingface' installa prima PyTorch e Transformers: "
                "pip install torch transformers"
            ) from exc

        if torch.cuda.is_available():
            device: int | str = 0
        elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            device = "mps"
        else:
            device = -1

        logger.info("Caricamento modello Hugging Face '%s' su device=%s...", self.model_name, device)
        self._hf_pipeline = pipeline(
            task="sentiment-analysis",
            model=self.model_name,
            tokenizer=self.model_name,
            device=device,
        )

    def predict_one(self, text: str) -> SentimentResult:
        """Predice sentiment e confidenza [0..1] per un singolo messaggio (già anonimizzato)."""
        return self.predict_batch([text])[0]

    def predict_batch(self, texts: Sequence[str], batch_size: int = 32) -> list[SentimentResult]:
        """Predice sentiment e confidenza per una lista di messaggi."""
        if not texts:
            return []

        normalized = [normalizza_segnaposto(t) if isinstance(t, str) else "" for t in texts]

        if self.backend == "lexical":
            results: list[SentimentResult] = []
            for item in normalized:
                if not item:
                    results.append({"sentiment": "neutro", "confidenza": 0.0})
                else:
                    lbl, conf = _score_lexical(item)
                    results.append({"sentiment": lbl, "confidenza": conf})
            return results

        results = [{"sentiment": "neutro", "confidenza": 0.0} for _ in normalized]
        valid_indices = [i for i, t in enumerate(normalized) if t]
        valid_texts = [normalized[i] for i in valid_indices]

        if valid_texts and self._hf_pipeline is not None:
            hf_outputs = self._hf_pipeline(
                valid_texts,
                batch_size=batch_size,
                truncation=True,
                max_length=512,
            )
            for idx, out in zip(valid_indices, hf_outputs):
                raw_label = str(out["label"]).lower()
                score = round(float(out["score"]), 4)
                mapped = MAPPA_ETICHETTE_HF.get(raw_label, "neutro")
                final_label: SentimentLabel = mapped if score >= self.confidence_threshold else "neutro"
                results[idx] = {"sentiment": final_label, "confidenza": score}

        return results

    def analyze_records(
        self,
        records: Sequence[Mapping[str, Any]],
        batch_size: int = 32,
    ) -> list[dict[str, Any]]:
        """
        Arricchisce una lista di record (da extractor.py o anonymizer.py) aggiungendo
        'sentiment' e 'confidenza', rimuovendo tassativamente eventuali 'note_operatore'.
        """
        if not records:
            return []

        texts_to_score: list[str] = []
        for rec in records:
            raw_text = (
                rec.get("testo_anonimizzato")
                or rec.get("messaggio_anonimizzato")
                or rec.get("testo")
                or rec.get("messaggio")
                or ""
            )
            texts_to_score.append(str(raw_text))

        predictions = self.predict_batch(texts_to_score, batch_size=batch_size)

        enriched: list[dict[str, Any]] = []
        for rec, pred in zip(records, predictions):
            clean_copy = {k: v for k, v in rec.items() if k != "note_operatore"}
            clean_copy["sentiment"] = pred["sentiment"]
            clean_copy["confidenza"] = pred["confidenza"]
            enriched.append(clean_copy)

        return enriched


def leggi_recensioni_da_word(docx_source: DocxInput) -> list[ReviewRecord]:
    """
    Estrae id_messaggio, testo_anonimizzato, voto_recensione e sentiment_reale da un file .docx.
    Supporta tabelle Word, paragrafi '[Voto: X] testo' e recensioni inline 'Autore - X/5 - gg/mm/aaaa'.
    """
    from docx import Document

    if isinstance(docx_source, (str, Path)):
        path = Path(docx_source)
        if not path.exists():
            raise FileNotFoundError(f"File Word non trovato in '{path}'.")
        documento = Document(str(path))
    elif isinstance(docx_source, bytes):
        documento = Document(io.BytesIO(docx_source))
    else:
        documento = Document(docx_source)

    righe: list[ReviewRecord] = []

    if documento.tables:
        for tabella in documento.tables:
            if len(tabella.rows) < 2:
                continue
            intestazioni = [c.text.strip().lower() for c in tabella.rows[0].cells]

            idx_id = next(
                (i for i, h in enumerate(intestazioni) if h in ("id", "id_messaggio") or h.startswith("id_")),
                None,
            )
            idx_voto = next(
                (i for i, h in enumerate(intestazioni) if any(k in h for k in ("voto", "stelle", "rating", "score"))),
                None,
            )
            idx_testo = next(
                (
                    i
                    for i, h in enumerate(intestazioni)
                    if i != idx_id and i != idx_voto and any(k in h for k in ("testo", "messaggio", "recensione"))
                ),
                1 if len(intestazioni) > 1 else 0,
            )

            for num_riga, riga in enumerate(tabella.rows[1:], start=1):
                celle = [c.text.strip() for c in riga.cells]
                testo = celle[idx_testo] if idx_testo is not None and idx_testo < len(celle) else ""
                if not testo:
                    continue

                id_msg = (
                    celle[idx_id]
                    if idx_id is not None and idx_id < len(celle) and celle[idx_id]
                    else f"MSG-{num_riga:03d}"
                )

                voto_raw = celle[idx_voto] if idx_voto is not None and idx_voto < len(celle) else ""
                match_voto = re.search(r"\b([1-5](?:[.,]\d+)?)\b", voto_raw)
                voto = float(match_voto.group(1).replace(",", ".")) if match_voto else None

                testo_norm = normalizza_segnaposto(testo)
                righe.append(
                    {
                        "id_messaggio": id_msg,
                        "testo_anonimizzato": testo_norm,
                        "voto_recensione": voto,
                        "sentiment_reale": mappa_voto_a_sentiment(voto),
                    }
                )

    if not righe:
        contatore = 1
        pending_voto: float | None = None

        for p in documento.paragraphs:
            riga_testo = p.text.strip()
            if not riga_testo:
                continue

            m_inline = RECENSIONE_INLINE_RE.match(riga_testo)
            if m_inline:
                raw_v = m_inline.group("v1") or m_inline.group("v2")
                voto_val = float(raw_v.replace(",", ".")) if raw_v else None
                inline_body = (m_inline.group("testo") or "").strip()
                if inline_body:
                    righe.append(
                        {
                            "id_messaggio": f"MSG-{contatore:03d}",
                            "testo_anonimizzato": normalizza_segnaposto(inline_body),
                            "voto_recensione": voto_val,
                            "sentiment_reale": mappa_voto_a_sentiment(voto_val),
                        }
                    )
                    contatore += 1
                    pending_voto = None
                else:
                    pending_voto = voto_val
                continue

            if pending_voto is not None:
                righe.append(
                    {
                        "id_messaggio": f"MSG-{contatore:03d}",
                        "testo_anonimizzato": normalizza_segnaposto(riga_testo),
                        "voto_recensione": pending_voto,
                        "sentiment_reale": mappa_voto_a_sentiment(pending_voto),
                    }
                )
                contatore += 1
                pending_voto = None
                continue

            m_pref = PARAGRAFO_VOTO_PREFIX_RE.match(riga_testo)
            if m_pref:
                voto_pref = float(m_pref.group(1).replace(",", "."))
                corpo = m_pref.group(2).strip()
            else:
                voto_pref = None
                corpo = riga_testo

            righe.append(
                {
                    "id_messaggio": f"MSG-{contatore:03d}",
                    "testo_anonimizzato": normalizza_segnaposto(corpo),
                    "voto_recensione": voto_pref,
                    "sentiment_reale": mappa_voto_a_sentiment(voto_pref),
                }
            )
            contatore += 1

    return righe


def conta_inversioni_gravi(y_true: Sequence[str], y_pred: Sequence[str]) -> int:
    """Conta quante volte 'positivo' viene predetto 'negativo' o viceversa."""
    return sum(
        1
        for yt, yp in zip(y_true, y_pred)
        if (yt == "positivo" and yp == "negativo") or (yt == "negativo" and yp == "positivo")
    )


def valuta_servizio(records: Sequence[ReviewRecord], service: MessageSentimentService, nome_metodo: str) -> EvaluationReport:
    """Calcola percentuale di accordo, inversioni gravi e matrice di confusione sulle recensioni con voto."""
    votate = [r for r in records if r["sentiment_reale"] is not None]
    if not votate:
        raise ValueError("Nessuna recensione con voto (1-5) trovata per calcolare l'accordo.")

    preds = service.predict_batch([r["testo_anonimizzato"] for r in votate])
    y_true = [str(r["sentiment_reale"]) for r in votate]
    y_pred = [p["sentiment"] for p in preds]

    concordi = sum(1 for yt, yp in zip(y_true, y_pred) if yt == yp)
    accordo = round((concordi / len(votate)) * 100.0, 1)

    matrice: dict[str, dict[str, int]] = {
        c_true: {c_pred: 0 for c_pred in CLASSI_ORDINATE} for c_true in CLASSI_ORDINATE
    }
    for yt, yp in zip(y_true, y_pred):
        if yt in matrice and yp in matrice[yt]:
            matrice[yt][yp] += 1

    return {
        "metodo": nome_metodo,
        "n_messaggi_totali": len(records),
        "n_recensioni_votate": len(votate),
        "recensioni_concordi": concordi,
        "percentuale_accordo": accordo,
        "inversioni_gravi": conta_inversioni_gravi(y_true, y_pred),
        "matrice_confusione": matrice,
    }


def _run_self_test() -> None:
    """Esegue un test automatico in memoria se non viene fornito un file .docx esterno."""
    service = MessageSentimentService(backend="lexical")
    campioni: list[ReviewRecord] = [
        {
            "id_messaggio": "MSG-001",
            "testo_anonimizzato": "Volontari gentilissimi al punto di Mirafiori, servizio ottimo e veloce! Grazie mille [NOME].",
            "voto_recensione": 5.0,
            "sentiment_reale": "positivo",
        },
        {
            "id_messaggio": "MSG-002",
            "testo_anonimizzato": "Accoglienza calorosa a Moncalieri. Sapere che il cibo arriva subito alle famiglie fa la differenza.",
            "voto_recensione": 5.0,
            "sentiment_reale": "positivo",
        },
        {
            "id_messaggio": "MSG-003",
            "testo_anonimizzato": "Buona iniziativa ma a Collegno mi hanno detto che non potevano prendere i latticini perché manca il frigo.",
            "voto_recensione": 3.0,
            "sentiment_reale": "neutro",
        },
        {
            "id_messaggio": "MSG-004",
            "testo_anonimizzato": "Volontari gentili, ma tempi di attesa lunghi per lo scarico dei pacchi.",
            "voto_recensione": 3.0,
            "sentiment_reale": "neutro",
        },
        {
            "id_messaggio": "MSG-005",
            "testo_anonimizzato": "A giugno già troppi turni scoperti e il furgone ogni tanto ci lascia a piedi. Serve più organizzazione.",
            "voto_recensione": 2.0,
            "sentiment_reale": "negativo",
        },
        {
            "id_messaggio": "MSG-006",
            "testo_anonimizzato": "Ho dovuto aspettare 40 minuti per consegnare del cibo perché non c'era nessuno al banco.",
            "voto_recensione": 2.0,
            "sentiment_reale": "negativo",
        },
    ]

    report = valuta_servizio(campioni, service, "Motore lessicale + bigrammi (senza PyTorch)")
    enriched = service.analyze_records(
        [{**c, "note_operatore": "NOTA RISERVATA DA SCARTARE"} for c in campioni]
    )

    assert all("note_operatore" not in r for r in enriched), "ERRORE: note_operatore non filtrata!"
    assert report["inversioni_gravi"] == 0, "ERRORE: rilevate inversioni gravi nel self-test!"
    assert report["percentuale_accordo"] == 100.0, f"Accordo atteso 100%, ottenuto {report['percentuale_accordo']}%"

    print("=== SELF-TEST SENTIMENT COMPLETATO CON SUCCESSO ===")
    print(
        f"Accordo sulle recensioni di test : {report['recensioni_concordi']}/{report['n_recensioni_votate']} "
        f"({report['percentuale_accordo']:.1f}%) | Inversioni gravi: {report['inversioni_gravi']}\n"
    )
    for rec in enriched:
        print(
            f"[{rec['id_messaggio']} | reale={rec['sentiment_reale']:8s} -> "
            f"pred={rec['sentiment']:8s} | conf={rec['confidenza']:.4f}] {rec['testo_anonimizzato']}"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Analisi del sentiment dei messaggi anonimizzati per il backend Buby Solidale."
    )
    parser.add_argument(
        "--docx",
        type=str,
        default=None,
        help="Percorso opzionale a un file .docx di recensioni anonimizzate per valutazione e export CSV",
    )
    parser.add_argument(
        "--backend",
        choices=["lexical", "huggingface"],
        default="lexical",
        help="Motore da usare: 'lexical' (leggero senza PyTorch, default) o 'huggingface'",
    )
    parser.add_argument(
        "--compare-hf",
        action="store_true",
        help="Confronta Baseline lessicale e Hugging Face sul file .docx applicando 'si tiene solo se va meglio'",
    )
    parser.add_argument(
        "--output-csv",
        type=str,
        default=str(DEFAULT_CSV_OUT),
        help="Percorso di salvataggio locale del CSV con sentiment (protetto da .gitignore)",
    )
    args = parser.parse_args()

    candidate_docx: Path | None = None
    if args.docx:
        candidate_docx = Path(args.docx)
    elif DEFAULT_DOCX_PATH.exists():
        candidate_docx = DEFAULT_DOCX_PATH

    if candidate_docx is None:
        _run_self_test()
    else:
        records = leggi_recensioni_da_word(candidate_docx)
        lex_service = MessageSentimentService(backend="lexical")
        lex_report = valuta_servizio(records, lex_service, "Baseline lessicale")

        active_service = lex_service
        active_report = lex_report

        if args.compare_hf or args.backend == "huggingface":
            hf_service = MessageSentimentService(backend="huggingface")
            hf_report = valuta_servizio(
                records,
                hf_service,
                f"Hugging Face ({DEFAULT_HF_MODEL})",
            )
            print(
                f"Accordo Baseline lessicale : {lex_report['percentuale_accordo']:.1f}% "
                f"({lex_report['recensioni_concordi']}/{lex_report['n_recensioni_votate']}, "
                f"inversioni gravi: {lex_report['inversioni_gravi']})"
            )
            print(
                f"Accordo Hugging Face       : {hf_report['percentuale_accordo']:.1f}% "
                f"({hf_report['recensioni_concordi']}/{hf_report['n_recensioni_votate']}, "
                f"inversioni gravi: {hf_report['inversioni_gravi']})"
            )

            if args.backend == "huggingface" or hf_report["percentuale_accordo"] > lex_report["percentuale_accordo"]:
                active_service = hf_service
                active_report = hf_report

        print(f"\nMetodo selezionato         : {active_report['metodo']}")
        print(
            f"Accordo finale             : {active_report['percentuale_accordo']:.1f}% "
            f"({active_report['recensioni_concordi']}/{active_report['n_recensioni_votate']})"
        )
        print(f"Inversioni gravi (pos/neg) : {active_report['inversioni_gravi']}")

        enriched_rows = active_service.analyze_records(records)
        out_csv = Path(args.output_csv)
        out_csv.parent.mkdir(parents=True, exist_ok=True)
        with open(out_csv, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=["id_messaggio", "testo_anonimizzato", "voto_recensione", "sentiment", "confidenza"],
            )
            writer.writeheader()
            for row in enriched_rows:
                writer.writerow(
                    {
                        "id_messaggio": row.get("id_messaggio", ""),
                        "testo_anonimizzato": row.get("testo_anonimizzato", ""),
                        "voto_recensione": row.get("voto_recensione", ""),
                        "sentiment": row.get("sentiment", "neutro"),
                        "confidenza": row.get("confidenza", 0.0),
                    }
                )
        print(f"Risultati salvati localmente in: {out_csv}")
