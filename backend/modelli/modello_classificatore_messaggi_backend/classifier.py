from __future__ import annotations

import logging
from pathlib import Path
import re
from typing import TypedDict

import joblib
import numpy as np

logger = logging.getLogger(__name__)

DEFAULT_WEIGHTS_PATH = Path(__file__).resolve().parent / "classifier_weights.joblib"
DEFAULT_MODEL_VERSION = "tfidf_logreg_anon_v2"

PLACEHOLDER_TAG_RE = re.compile(
    r"\[(?:PERSONA|NOME|TELEFONO|EMAIL|CODICE_FISCALE|CF|DATO_NASCOSTO)\]",
    re.IGNORECASE,
)


def _clean_for_inference(text: str) -> str:
    cleaned = PLACEHOLDER_TAG_RE.sub(" ", text)
    return re.sub(r"\s+", " ", cleaned).strip()


class ClassificationResult(TypedDict):
    categoria_predetta: str
    confidenza: float
    modello_versione: str


class MessageClassifierService:
    """
    Servizio di classificazione messaggi (TF-IDF + Logistic Regression su testi anonimizzati).
    Da istanziare UNA SOLA VOLTA all'avvio dell'applicazione.
    """

    def __init__(self, weights_path: str | Path = DEFAULT_WEIGHTS_PATH) -> None:
        weights_file = Path(weights_path)
        if not weights_file.exists():
            raise FileNotFoundError(
                f"File dei pesi non trovato in '{weights_file}'. "
                "Esegui prima 'python train_classifier.py --docx ...' per generarlo."
            )

        logger.info("Caricamento modello TF-IDF da '%s'...", weights_file)
        artifact = joblib.load(weights_file)
        self.pipeline = artifact["pipeline"]
        self.model_version: str = str(artifact.get("model_version", DEFAULT_MODEL_VERSION))
        self.classes: list[str] = [str(c).lower() for c in self.pipeline.classes_]

    def predict_one(self, text: str) -> ClassificationResult:
        return self.predict_batch([text])[0]

    def predict_batch(self, texts: list[str]) -> list[ClassificationResult]:
        if not texts:
            return []

        cleaned_map: dict[int, str] = {}
        for idx, raw in enumerate(texts):
            if isinstance(raw, str):
                cleaned = _clean_for_inference(raw)
                if cleaned:
                    cleaned_map[idx] = cleaned

        valid_indices = list(cleaned_map.keys())
        valid_texts = [cleaned_map[i] for i in valid_indices]

        predictions_map: dict[int, ClassificationResult] = {}
        if valid_texts:
            probabilities = self.pipeline.predict_proba(valid_texts)
            best_class_indices = np.argmax(probabilities, axis=1)

            for batch_pos, original_idx in enumerate(valid_indices):
                class_idx = int(best_class_indices[batch_pos])
                conf = min(1.0, max(0.0, round(float(probabilities[batch_pos, class_idx]), 4)))
                predictions_map[original_idx] = {
                    "categoria_predetta": self.classes[class_idx],
                    "confidenza": conf,
                    "modello_versione": self.model_version,
                }

        return [
            predictions_map.get(
                i,
                {
                    "categoria_predetta": "logistica_e_orari",
                    "confidenza": 0.0,
                    "modello_versione": self.model_version,
                },
            )
            for i in range(len(texts))
        ]


if __name__ == "__main__":
    service = MessageClassifierService()
    esempi = [
        "Abbiamo 80 kg di yogurt e formaggi freschi in eccedenza da donare giovedì. [PERSONA]",
        "Oggi ho la febbre e non riesco a coprire il turno del mattino a Collegno.",
        "Vi chiediamo cortesemente l'attestato di donazione per il bilancio sociale.",
        "Ho portato 20 kg di latticini ma li avete rifiutati perché manca il frigorifero!",
    ]
    for msg, res in zip(esempi, service.predict_batch(esempi)):
        print(f"[{res['categoria_predetta']} | conf={res['confidenza']:.4f} | {res['modello_versione']}] -> {msg}")
