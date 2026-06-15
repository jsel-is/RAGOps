"""Sentence Transformers embedding service with lazy initialization."""

from functools import lru_cache

import numpy as np
from numpy.typing import NDArray
from sentence_transformers import SentenceTransformer

from app.config import Settings, get_settings
from app.logging_config import get_logger

logger = get_logger(__name__)


class EmbeddingService:
    """Wraps Sentence Transformers for normalized query and document embeddings."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._model: SentenceTransformer | None = None

    def _get_model(self) -> SentenceTransformer:
        if self._model is None:
            logger.info("Loading embedding model: %s", self._settings.embedding_model)
            self._model = SentenceTransformer(self._settings.embedding_model)
        return self._model

    @property
    def dimension(self) -> int:
        """Return the embedding vector dimension."""
        model = self._get_model()
        dim = model.get_embedding_dimension()
        if dim is None and hasattr(model, "get_sentence_embedding_dimension"):
            dim = model.get_sentence_embedding_dimension()
        if dim is None:
            raise RuntimeError("Embedding model did not report a vector dimension")
        return dim

    def embed_query(self, text: str) -> NDArray[np.float32]:
        """Embed a single query string with normalization."""
        vector = self._get_model().encode(
            text,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return np.asarray(vector, dtype=np.float32)

    def embed_documents(self, texts: list[str], batch_size: int = 32) -> NDArray[np.float32]:
        """Embed multiple documents in batches with normalization."""
        vectors = self._get_model().encode(
            texts,
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)


@lru_cache
def get_embedding_service() -> EmbeddingService:
    """Return a cached embedding service singleton."""
    return EmbeddingService()
