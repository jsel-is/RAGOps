"""Retrieval service for semantic search."""

from app.config import Settings, get_settings
from app.embeddings.service import EmbeddingService, get_embedding_service
from app.logging_config import get_logger
from app.models.api import SearchFilters
from app.models.domain import RetrievedChunk
from app.observability.metrics import EMBEDDING_DURATION, VECTOR_QUERY_DURATION
from app.retrieval.diversity import apply_diversity_controls
from app.retrieval.filters import build_qdrant_filter
from app.retrieval.qdrant_store import QdrantStore
from app.retrieval.rerank import rerank

logger = get_logger(__name__)


class Retriever:
    """Embeds queries and retrieves ranked document chunks."""

    def __init__(
        self,
        store: QdrantStore | None = None,
        embedding_service: EmbeddingService | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._embedding_service = embedding_service or get_embedding_service()
        self._store = store or QdrantStore(
            settings=self._settings,
            embedding_service=self._embedding_service,
        )

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        minimum_score: float | None = None,
        filters: SearchFilters | None = None,
    ) -> list[RetrievedChunk]:
        effective_top_k = top_k or self._settings.retrieval_top_k
        effective_min_score = minimum_score or self._settings.minimum_similarity_score
        candidate_k = max(self._settings.retrieval_candidate_k, effective_top_k)

        with EMBEDDING_DURATION.time():
            query_vector = self._embedding_service.embed_query(query)
        qdrant_filter = build_qdrant_filter(filters)

        with VECTOR_QUERY_DURATION.time():
            raw_results = self._store.query_vectors(
                vector=query_vector.tolist(),
                top_k=candidate_k,
                filters=qdrant_filter,
            )

        filtered: list[RetrievedChunk] = []
        for chunk, score in raw_results:
            if score < effective_min_score:
                continue
            filtered.append(
                RetrievedChunk(
                    chunk=chunk,
                    similarity_score=score,
                    citation_label="",
                )
            )

        reranked = rerank(query, filtered)

        diversified = apply_diversity_controls(
            reranked,
            top_k=effective_top_k,
            max_chunks_per_source=self._settings.max_chunks_per_source,
            near_duplicate_threshold=self._settings.near_duplicate_similarity_threshold,
            presorted=True,
        )

        for index, item in enumerate(diversified, start=1):
            item.citation_label = f"S{index}"

        logger.info(
            "Retrieved %d chunks for query (top_k=%d, min_score=%.2f)",
            len(diversified),
            effective_top_k,
            effective_min_score,
        )
        return diversified
