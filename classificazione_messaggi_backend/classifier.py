from __future__ import annotations

import logging
from pathlib import Path
from typing import TypedDict

import joblib
import numpy as np
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)


class ClassificationResult(TypedDict):
    categoria_predetta: str
    confidenza: float


class MessageClassifierService:
    """
    Servizio di classificazione messaggi per il Backend.
    Da istanziare UNA SOLA VOLTA all'avvio dell'applicazione.
    """

    def __init__(
        self,
        weights_path: str | Path = "artifacts/classifier_weights.joblib",
        device: str = "cpu",
    ) -> None:
        weights_file = Path(weights_path)
        if not weights_file.exists():
            raise FileNotFoundError(
                f"File dei pesi non trovato in '{weights_file}'. "
                "Esegui prima 'python train_classifier.py' per generarlo."
            )

        artifact = joblib.load(weights_file)
        self.model_name: str = artifact["model_name"]
        self.clf = artifact["clf"]

        logger.info("Caricamento SentenceTransformer '%s' su %s...", self.model_name, device)
        self.embedder = SentenceTransformer(self.model_name, device=device)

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
            embeddings = self.embedder.encode(
                valid_texts,
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
            probabilities = self.clf.predict_proba(embeddings)
            best_class_indices = np.argmax(probabilities, axis=1)

            for batch_pos, original_idx in enumerate(valid_indices):
                class_idx = int(best_class_indices[batch_pos])
                predictions_map[original_idx] = {
                    "categoria_predetta": str(self.clf.classes_[class_idx]),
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
    # Test rapido da VS Code (eseguire dopo train_classifier.py)
    default_weights = Path("artifacts/classifier_weights.joblib")
    if not default_weights.exists():
        print(
            "Pesi non ancora presenti. Esegui prima:\n"
            "  python train_classifier.py --docx comunicazioni_e_note_storico_4_anni.docx"
        )
    else:
        service = MessageClassifierService(default_weights)
        esempi = [
            "Abbiamo 80 kg di yogurt e formaggi freschi in eccedenza da donare giovedì.",
            "Oggi ho la febbre e non riesco a coprire il turno del mattino a Collegno.",
            "Vi chiediamo cortesemente l'attestato di donazione per il bilancio sociale.",
            "Ho portato 20 kg di latticini ma li avete rifiutati perché manca il frigorifero!",
        ]
        for msg, res in zip(esempi, service.predict_batch(esempi)):
            print(f"[{res['categoria_predetta']} | conf={res['confidenza']:.4f}] -> {msg}")
