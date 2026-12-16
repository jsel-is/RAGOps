"""Tests for retrieval diversity post-processing."""

from app.models.domain import DocumentChunk, DocumentMetadata, RetrievedChunk
from app.retrieval.diversity import apply_diversity_controls


def _chunk(source: str, text: str, chunk_id: str = "id-1") -> RetrievedChunk:
    return RetrievedChunk(
        chunk=DocumentChunk(
            id=chunk_id,
            logical_id=f"{source}#section",
            text=text,
            chunk_number=1,
            metadata=DocumentMetadata(source=source),
        ),
        similarity_score=0.9,
        citation_label="",
    )


def test_removes_exact_duplicate_ids() -> None:
    candidates = [
        _chunk("a.md", "same", "id-1"),
        _chunk("a.md", "same", "id-1"),
    ]
    result = apply_diversity_controls(
        candidates, top_k=5, max_chunks_per_source=2, near_duplicate_threshold=0.95
    )
    assert len(result) == 1


def test_removes_near_duplicate_text() -> None:
    text = "Nearly identical chunk content for testing purposes."
    candidates = [
        _chunk("a.md", text, "id-1"),
        _chunk("b.md", text, "id-2"),
    ]
    result = apply_diversity_controls(
        candidates, top_k=5, max_chunks_per_source=2, near_duplicate_threshold=0.95
    )
    assert len(result) == 1


def test_enforces_max_chunks_per_source() -> None:
    candidates = [
        _chunk("a.md", "one", "id-1"),
        _chunk("a.md", "two", "id-2"),
        _chunk("a.md", "three", "id-3"),
        _chunk("b.md", "four", "id-4"),
    ]
    result = apply_diversity_controls(
        candidates, top_k=5, max_chunks_per_source=2, near_duplicate_threshold=0.5
    )
    assert len(result) == 3
    assert sum(1 for item in result if item.chunk.metadata.source == "a.md") == 2


def test_preserves_rank_order() -> None:
    candidates = [
        RetrievedChunk(
            chunk=DocumentChunk(
                id="id-high",
                logical_id="a.md#high",
                text="high",
                chunk_number=1,
                metadata=DocumentMetadata(source="a.md"),
            ),
            similarity_score=0.95,
            citation_label="",
        ),
        RetrievedChunk(
            chunk=DocumentChunk(
                id="id-low",
                logical_id="b.md#low",
                text="low",
                chunk_number=1,
                metadata=DocumentMetadata(source="b.md"),
            ),
            similarity_score=0.5,
            citation_label="",
        ),
    ]
    result = apply_diversity_controls(
        candidates, top_k=2, max_chunks_per_source=2, near_duplicate_threshold=0.95
    )
    assert result[0].chunk.id == "id-high"


def test_allows_two_necessary_chunks_same_source() -> None:
    candidates = [
        _chunk("a.md", "alpha section discusses replica oscillation metrics", "id-1"),
        RetrievedChunk(
            chunk=DocumentChunk(
                id="id-2",
                logical_id="a.md#section-two",
                text="beta section covers remediation steps for stabilization",
                chunk_number=2,
                metadata=DocumentMetadata(source="a.md"),
            ),
            similarity_score=0.85,
            citation_label="",
        ),
        _chunk("b.md", "gamma section unrelated queue monitoring guidance", "id-3"),
    ]
    result = apply_diversity_controls(
        candidates, top_k=3, max_chunks_per_source=2, near_duplicate_threshold=0.95
    )
    assert len(result) == 3
