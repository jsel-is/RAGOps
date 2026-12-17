"""Tests for the retrieval service."""

from unittest.mock import MagicMock

import numpy as np
import pytest
from prometheus_client import REGISTRY

from app.config import Settings
from app.models.domain import DocumentChunk, DocumentMetadata
from app.retrieval.retriever import Retriever


def _make_chunk(source: str, text: str, chunk_number: int = 1) -> DocumentChunk:
    return DocumentChunk(
        id=f"id-{source}-{chunk_number}",
        logical_id=f"{source}#section-{chunk_number}",
        text=text,
        chunk_number=chunk_number,
        metadata=DocumentMetadata(source=source),
    )


@pytest.fixture
def mock_store() -> MagicMock:
    return MagicMock()


@pytest.fixture
def mock_embedding() -> MagicMock:
    emb = MagicMock()
    emb.embed_query.return_value = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    return emb


def test_retriever_filters_low_scores(mock_store: MagicMock, mock_embedding: MagicMock) -> None:
    settings = Settings(MINIMUM_SIMILARITY_SCORE=0.5, RETRIEVAL_TOP_K=5)
    mock_store.query_vectors.return_value = [
        (_make_chunk("good.md", "relevant content"), 0.9),
        (_make_chunk("bad.md", "irrelevant"), 0.2),
    ]

    retriever = Retriever(
        store=mock_store,
        embedding_service=mock_embedding,
        settings=settings,
    )
    results = retriever.retrieve("test query")
    assert len(results) == 1
    assert results[0].chunk.metadata.source == "good.md"


def test_retriever_assigns_citation_labels(
    mock_store: MagicMock,
    mock_embedding: MagicMock,
) -> None:
    settings = Settings(MINIMUM_SIMILARITY_SCORE=0.1, RETRIEVAL_TOP_K=5)
    mock_store.query_vectors.return_value = [
        (_make_chunk("a.md", "content a"), 0.9),
        (_make_chunk("b.md", "content b"), 0.8),
    ]

    retriever = Retriever(store=mock_store, embedding_service=mock_embedding, settings=settings)
    results = retriever.retrieve("query")
    assert results[0].citation_label == "S1"
    assert results[1].citation_label == "S2"


def test_retriever_deduplicates_similar_chunks(
    mock_store: MagicMock,
    mock_embedding: MagicMock,
) -> None:
    settings = Settings(MINIMUM_SIMILARITY_SCORE=0.1, RETRIEVAL_TOP_K=5)
    duplicate_text = "This is identical content for deduplication test."
    mock_store.query_vectors.return_value = [
        (_make_chunk("a.md", duplicate_text), 0.9),
        (_make_chunk("b.md", duplicate_text), 0.85),
    ]

    retriever = Retriever(store=mock_store, embedding_service=mock_embedding, settings=settings)
    results = retriever.retrieve("query")
    assert len(results) == 1


def test_retriever_empty_results(mock_store: MagicMock, mock_embedding: MagicMock) -> None:
    settings = Settings()
    mock_store.query_vectors.return_value = []

    retriever = Retriever(store=mock_store, embedding_service=mock_embedding, settings=settings)
    results = retriever.retrieve("query with no matches")
    assert results == []


def test_retriever_records_embedding_and_query_time(
    mock_store: MagicMock,
    mock_embedding: MagicMock,
) -> None:
    def count(name: str) -> float:
        return REGISTRY.get_sample_value(f"ragops_{name}_duration_seconds_count") or 0.0

    mock_store.query_vectors.return_value = []
    before = count("embedding"), count("vector_query")
    Retriever(store=mock_store, embedding_service=mock_embedding).retrieve("question")
    assert (count("embedding"), count("vector_query")) == (before[0] + 1, before[1] + 1)
