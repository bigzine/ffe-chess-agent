"""Modèle d'embedding (sentence-transformers), chargé une seule fois et partagé.

Par défaut : Qwen/Qwen3-Embedding-0.6B (1024 dimensions, multilingue). Les articles Wikichess
sont en anglais mais les jeunes joueurs posent leurs questions en français : un modèle
multilingue permet de rapprocher « défense sicilienne » de « Sicilian Defence ».

Les modèles Qwen3-Embedding attendent une instruction côté requête (prompt "query") ;
les documents sont encodés sans instruction.
"""

import logging
import threading

from app.core.config import Settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._model = None
        self._lock = threading.Lock()

    @property
    def model_name(self) -> str:
        return self._settings.embedding_model

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def _get_model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    # Import paresseux : torch est lourd, inutile pour les autres endpoints/tests
                    import torch
                    from sentence_transformers import SentenceTransformer

                    dtype = self._settings.embedding_dtype
                    logger.info("Chargement du modèle d'embedding %s (%s)…", self.model_name, dtype)
                    self._model = SentenceTransformer(
                        self.model_name,
                        device=self._settings.embedding_device,
                        # bfloat16 divise la mémoire par 2 (≈1,2 Go au lieu de 2,4 Go pour Qwen3-0.6B)
                        model_kwargs={"torch_dtype": getattr(torch, dtype)},
                    )
                    logger.info("Modèle chargé (dimension %s)", self.dimension)
        return self._model

    def preload(self) -> None:
        try:
            self._get_model()
        except Exception:  # noqa: BLE001 - le chargement sera retenté à la 1re requête
            logger.exception("Préchargement du modèle d'embedding impossible")

    @property
    def dimension(self) -> int:
        model = self._get_model()
        get_dim = getattr(model, "get_embedding_dimension", None) or model.get_sentence_embedding_dimension
        return int(get_dim())

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        model = self._get_model()
        vectors = model.encode(
            texts,
            batch_size=self._settings.embedding_batch_size,
            normalize_embeddings=True,
            show_progress_bar=len(texts) > 32,
        )
        return [[float(x) for x in v] for v in vectors]

    def embed_query(self, text: str) -> list[float]:
        model = self._get_model()
        kwargs = {"prompt_name": "query"} if "query" in (getattr(model, "prompts", None) or {}) else {}
        return [float(x) for x in model.encode([text], normalize_embeddings=True, **kwargs)[0]]
