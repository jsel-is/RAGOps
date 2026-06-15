"""Tests for the lexical reranker."""

from app.models.domain import DocumentChunk, DocumentMetadata, RetrievedChunk
from app.retrieval.rerank import rerank


def _item(logical_id: str, text: str, score: float) -> RetrievedChunk:
    source, _, _ = logical_id.partition("#")
    return RetrievedChunk(
        chunk=DocumentChunk(
            id=logical_id,
            logical_id=logical_id,
            text=text,
            chunk_number=1,
            metadata=DocumentMetadata(source=source),
        ),
        similarity_score=score,
        citation_label="",
    )


def test_heading_overlap_promotes_matching_section() -> None:
    # Lower dense score but exact heading match should overtake a near-tie.
    candidates = [
        _item("postmortem.md#what-happened", "general narrative", 0.61),
        _item("postmortem.md#root-cause", "the cause of the failure", 0.60),
    ]
    result = rerank("what was the root cause", candidates)
    assert result[0].chunk.logical_id == "postmortem.md#root-cause"


def test_strong_dense_score_not_overridden_by_weak_overlap() -> None:
    candidates = [
        _item("a.md#alpha", "irrelevant text", 0.90),
        _item("b.md#beta", "beta", 0.50),
    ]
    result = rerank("beta", candidates)
    assert result[0].chunk.logical_id == "a.md#alpha"


def test_rerank_is_stable_without_overlap() -> None:
    candidates = [
        _item("a.md#one", "xxx", 0.80),
        _item("b.md#two", "yyy", 0.70),
    ]
    result = rerank("zzz", candidates)
    assert [c.chunk.logical_id for c in result] == ["a.md#one", "b.md#two"]
