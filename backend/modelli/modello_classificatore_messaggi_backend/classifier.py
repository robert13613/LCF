from __future__ import annotations

import logging
from pathlib import Path
from typing import TypedDict

import joblib
import numpy as np

logger = logging.getLogger(__name__)

DEFAULT_WEIGHTS_PATH = Path(__file__).resolve().parent / "classifier_weights.joblib"


class ClassificationResult(TypedDict):
    categoria_predetta: str
    confidenza: float


class MessageClassifierService:
    """
    Servizio di classificazione messaggi (TF-IDF + Logistic Regression) per il Backend.
    Da istanziare UNA SOLA VOLTA all'avvio dell'applicazione.
    """

    def __init__(
        self,
        weights_path: str | Path = DEFAULT_WEIGHTS_PATH,
    ) -> None:
        weights_file = Path(weights_path)
        if not weights_file.exists():
            raise FileNotFoundError(
                f"File dei pesi non trovato in '{weights_file}'. "
                "Esegui prima 'python train_classifier.py' per generarlo."
            )

        logger.info("Caricamento modello TF-IDF da '%s'...", weights_file)
        artifact = joblib.load(weights_file)
        self.pipeline = artifact["pipeline"]
        self.classes: list[str] = [str(c) for c in self.pipeline.classes_]

    def predict_one(self, text: str) -> ClassificationResult:
        """Classifica un singolo messaggio restituendo categoria_predetta e confidenza [0..1]."""
        return self.predict_batch([text])[0]

    def predict_batch(self, texts: list[str]) -> list[ClassificationResult]:
        """Classifica una lista di messaggi in un'unica chiamata vettorizzata."""
        if not texts:
            return []

        valid_indices = [
            i for i, t in enumerate(texts) if isinstance(t, str) and t.strip()
        ]
        valid_texts = [texts[i].strip() for i in valid_indices]

        predictions_map: dict[int, ClassificationResult] = {}
        if valid_texts:
            probabilities = self.pipeline.predict_proba(valid_texts)
            best_class_indices = np.argmax(probabilities, axis=1)

            for batch_pos, original_idx in enumerate(valid_indices):
                class_idx = int(best_class_indices[batch_pos])
                predictions_map[original_idx] = {
                    "categoria_predetta": self.classes[class_idx],
                    "confidenza": round(float(probabilities[batch_pos, class_idx]), 4),
                }

        return [
            predictions_map.get(
                i,
                {"categoria_predetta": "NON_CLASSIFICABILE", "confidenza": 0.0},
            )
            for i in range(len(texts))
        ]


if __name__ == "__main__":
    if not DEFAULT_WEIGHTS_PATH.exists():
        print(
            f"Pesi non ancora presenti in '{DEFAULT_WEIGHTS_PATH}'. Esegui prima:\n"
            "  python train_classifier.py --docx comunicazioni_e_note_storico_4_anni.docx"
        )
    else:
        service = MessageClassifierService()
        esempi = [
            "Abbiamo 80 kg di yogurt e formaggi freschi in eccedenza da donare giovedì.",
            "Oggi ho la febbre e non riesco a coprire il turno del mattino a Collegno.",
            "Vi chiediamo cortesemente l'attestato di donazione per il bilancio sociale.",
            "Ho portato 20 kg di latticini ma li avete rifiutati perché manca il frigorifero!",
        ]
        for msg, res in zip(esempi, service.predict_batch(esempi)):
            print(f"[{res['categoria_predetta']} | conf={res['confidenza']:.4f}] -> {msg}")