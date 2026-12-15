from __future__ import annotations

import logging
from collections.abc import Mapping
import re
from typing import Any, TypedDict

import spacy
from spacy.language import Language

logger = logging.getLogger(__name__)

DEFAULT_SPACY_MODEL = "it_core_news_sm"

# Supporto al modello small: nomi propri italiani ricorrenti (Colab + storico Buby Solidale)
NOMI_COMUNI: list[str] = [
    "alberto", "alessandro", "alessio", "andrea", "anna", "antonio",
    "beatrice", "bruno", "carlo", "chiara", "claudia", "claudio", "cristina",
    "daniele", "dario", "davide", "elena", "elisa", "enrico", "enzo",
    "fabio", "fabrizio", "federica", "filippo", "franca", "francesca",
    "francesco", "franco", "giacomo", "gianfranco", "gianni", "giorgio",
    "giovanna", "giovanni", "giulia", "giuseppe", "ivan", "laura", "lorenzo",
    "luca", "lucia", "luigi", "marco", "maria", "mario", "marisa", "marta",
    "matteo", "massimo", "michele", "monica", "nadia", "ornella", "paola",
    "paolo", "patrizia", "peter", "pietro", "renato", "riccardo", "rita",
    "roberta", "roberto", "rosa", "samuele", "sandro", "sara", "silvia",
    "simona", "simone", "sofia", "stefania", "stefano", "teresa", "tommaso",
    "valentina", "walter",
]

# Parole di apertura/chiusura, festività e punti di ritiro che NON devono diventare [NOME]
STOPWORDS_PER: set[str] = {
    # Formule di apertura/chiusura (evita falsi positivi di it_core_news_sm)
    "saluti", "buongiorno", "buonasera", "cordiali", "cordiali saluti",
    "distinti saluti", "gentile", "gentili", "grazie", "ciao", "salve",
    "spett", "contatto", "richiesta", "oggetto", "urgente",
    # Festività spesso ambigue con nomi propri
    "natale", "pasqua", "ferragosto",
    # Punti di ritiro, quartieri e comuni operativi di Buby Solidale
    "torino", "barriera", "mirafiori", "moncalieri", "collegno", "chieri",
    "nichelino", "venaria", "venaria reale", "sestriere", "grugliasco",
    "pino torinese", "valsusa", "piemonte",
    # Enti, scuole e parrocchie partner (non persone fisiche)
    "buby", "buby solidale", "don milani", "san giuseppe",
    "cascina bellavista", "il girasole", "il ponte",
}

REGEX_RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "CF",
        re.compile(
            r"(?<![A-Za-z0-9])[A-Za-z]{6}\d{2}[A-Za-z]\d{2}[A-Za-z]\d{3}[A-Za-z](?![A-Za-z0-9])"
        ),
    ),
    (
        "EMAIL",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
    (
        "TELEFONO",
        re.compile(
            r"(?<!\d)(?:(?:\+|00)39[\s.-]?)?(?:3\d{2}[\s.-]?\d{3}[\s.-]?\d{3,4}|0\d{1,3}[\s.-]?\d{3,4}[\s.-]?\d{3,4}|0\d{1,3}[\s.-]?\d{5,8})(?!\d)"
        ),
    ),
]


class AnonymizedPayload(TypedDict):
    messaggio_anonimizzato: str


def _configure_entity_ruler(nlp: Language) -> Language:
    """Aggiunge i pattern EntityRuler prima del componente NER di spaCy."""
    if "entity_ruler" not in nlp.pipe_names:
        ruler = (
            nlp.add_pipe("entity_ruler", before="ner")
            if "ner" in nlp.pipe_names
            else nlp.add_pipe("entity_ruler")
        )
        ruler.add_patterns([
            # Titolo + Nome + Cognome (es. Prof.ssa Anna Colombo, Dott. Massimo Riva)
            {
                "label": "PER",
                "pattern": [
                    {"LOWER": {"IN": ["dott", "dott.", "dott.ssa", "prof", "prof.", "prof.ssa", "sig", "sig.", "sig.ra"]}},
                    {"TEXT": ".", "OP": "?"},
                    {"LOWER": {"IN": NOMI_COMUNI}},
                    {"IS_TITLE": True, "IS_ALPHA": True, "OP": "?"},
                ],
            },
            # Appellativo religioso + Nome (es. don Luca; "Don Milani" è protetto da STOPWORDS_PER)
            {
                "label": "PER",
                "pattern": [
                    {"LOWER": "don"},
                    {"IS_TITLE": True, "IS_ALPHA": True},
                ],
            },
            # Doppio nome + Cognome (es. Maria Teresa Bosio)
            {
                "label": "PER",
                "pattern": [
                    {"LOWER": {"IN": NOMI_COMUNI}},
                    {"LOWER": {"IN": NOMI_COMUNI}},
                    {"IS_TITLE": True, "IS_ALPHA": True},
                ],
            },
            # Nome + particella opzionale + Cognome (es. Marco Rossi, Silvia De Luca)
            {
                "label": "PER",
                "pattern": [
                    {"LOWER": {"IN": NOMI_COMUNI}},
                    {"LOWER": {"IN": ["de", "di", "del", "della", "lo", "la"]}, "OP": "?"},
                    {"IS_TITLE": True, "IS_ALPHA": True},
                ],
            },
            # Nome + iniziale puntata nelle recensioni (es. Chiara V., Marco P.)
            {
                "label": "PER",
                "pattern": [
                    {"LOWER": {"IN": NOMI_COMUNI}},
                    {"TEXT": {"REGEX": r"^[A-Z]\.?$"}},
                ],
            },
        ])
    return nlp


def _has_overlap(start: int, end: int, spans: list[tuple[int, int, str]]) -> bool:
    return any(not (end <= s or start >= e) for s, e, _ in spans)


class MessageAnonymizerService:
    """
    Servizio di anonimizzazione messaggi (Regex + spaCy NER) per il Backend.
    Da istanziare UNA SOLA VOLTA all'avvio dell'applicazione.
    """

    def __init__(
        self,
        model_name: str = DEFAULT_SPACY_MODEL,
        nlp: Language | None = None,
    ) -> None:
        if nlp is not None:
            self.nlp = _configure_entity_ruler(nlp)
        else:
            logger.info("Caricamento modello spaCy '%s'...", model_name)
            try:
                loaded_nlp = spacy.load(model_name)
            except OSError as exc:
                raise RuntimeError(
                    f"Modello spaCy '{model_name}' non trovato nell'ambiente. "
                    f"Installalo eseguendo: python -m spacy download {model_name}"
                ) from exc
            self.nlp = _configure_entity_ruler(loaded_nlp)

    def _apply_spans(self, text: str, doc: spacy.tokens.Doc) -> str:
        spans: list[tuple[int, int, str]] = []

        # 1. Estrazione tramite Regex (CF, EMAIL, TELEFONO)
        for label, pattern in REGEX_RULES:
            for match in pattern.finditer(text):
                if not _has_overlap(match.start(), match.end(), spans):
                    spans.append((match.start(), match.end(), f"[{label}]"))

        # 2. Estrazione entità PER tramite spaCy (escludendo stopwords/sedi e sovrapposizioni)
        for ent in doc.ents:
            cleaned = ent.text.strip().lower()
            if ent.label_ == "PER" and cleaned not in STOPWORDS_PER:
                if not _has_overlap(ent.start_char, ent.end_char, spans):
                    spans.append((ent.start_char, ent.end_char, "[NOME]"))

        # 3. Sostituzione da destra a sinistra per preservare gli indici dei caratteri
        spans.sort(key=lambda x: x[0], reverse=True)
        anonymized = text
        for start, end, placeholder in spans:
            anonymized = anonymized[:start] + placeholder + anonymized[end:]

        return anonymized

    def anonymize_one(self, text: str) -> str:
        """Anonimizza un singolo messaggio sostituendo [CF], [EMAIL], [TELEFONO] e [NOME]."""
        if not isinstance(text, str) or not text:
            return ""
        doc = self.nlp(text)
        return self._apply_spans(text, doc)

    def anonymize_batch(self, texts: list[str], batch_size: int = 64) -> list[str]:
        """Anonimizza una lista di messaggi sfruttando nlp.pipe per il Backend."""
        if not texts:
            return []

        results = [""] * len(texts)
        valid_indices = [i for i, t in enumerate(texts) if isinstance(t, str) and t]
        valid_texts = [texts[i] for i in valid_indices]

        if valid_texts:
            for idx, doc in zip(valid_indices, self.nlp.pipe(valid_texts, batch_size=batch_size)):
                results[idx] = self._apply_spans(texts[idx], doc)

        return results

    def build_gemini_payload(self, ticket: Mapping[str, Any]) -> AnonymizedPayload:
        """
        Prepara il payload sicuro per servizi esterni / LLM (es. Gemini):
        - Invia SOLO il messaggio anonimizzato (legge 'messaggio' o 'testo').
        - Scarta tassativamente 'note_operatore' e qualsiasi altro metadato interno.
        """
        raw_message = ticket.get("messaggio")
        if raw_message is None:
            raw_message = ticket.get("testo", "")
        return {
            "messaggio_anonimizzato": self.anonymize_one(str(raw_message or ""))
        }


# Istanza singleton lazy per compatibilità diretta con le funzioni del notebook Colab
_default_service: MessageAnonymizerService | None = None


def _get_default_service() -> MessageAnonymizerService:
    global _default_service
    if _default_service is None:
        _default_service = MessageAnonymizerService()
    return _default_service


def anonymize_message(text: str) -> str:
    """Funzione compatibile col notebook Colab: anonimizza una stringa."""
    return _get_default_service().anonymize_one(text)


def build_gemini_payload(ticket: Mapping[str, Any]) -> AnonymizedPayload:
    """Funzione compatibile col notebook Colab: genera payload senza note_operatore."""
    return _get_default_service().build_gemini_payload(ticket)


if __name__ == "__main__":
    service = MessageAnonymizerService()
    esempi_test = [
        {
            "messaggio": "Sono Elena Conti (CNTLNE90A41F205X), tel. +39 347 987 6543, email elena.conti@mail.it.",
            "note_operatore": "Richiesta urgente",
        },
        {
            "messaggio": "Possiamo concordare il ritiro presso l'Istituto Comprensivo Don Milani? Prof.ssa Anna Colombo, tel. 011 555 0187",
            "note_operatore": "OP01 - B0360: Nota riservata operatore",
        },
        {
            "messaggio": "Grazie per la distribuzione di Pasqua a Barriera e Mirafiori! don Luca",
            "note_operatore": "Non esportare mai",
        },
        {
            "messaggio": "Salve, il mio CF è PLLNDR75C12L219X. Rimandate la ricevuta a andrea.pellegrino@mailprova.example. Andrea Pellegrino",
            "note_operatore": "Controllo contabile",
        },
    ]

    for idx, record in enumerate(esempi_test, start=1):
        payload = service.build_gemini_payload(record)
        assert "note_operatore" not in payload, "ERRORE: le note operatore non devono passare!"
        print(f"--- Test {idx:02d} ---")
        print(f"PRIMA: {record['messaggio']}")
        print(f"DOPO : {payload['messaggio_anonimizzato']}\n")
