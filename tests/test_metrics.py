"""Legacy metrics tests — kept for backward compatibility."""

from app.evaluation.dataset import EvaluationQuestion
from app.evaluation.metrics import hit_rate_at_k, mean_reciprocal_rank, recall_at_k
from app.models.domain import DocumentChunk, DocumentMetadata, RetrievedChunk


def _result(source: str, rank: int) -> RetrievedChunk:
    chunk = DocumentChunk(
        id=f"id-{source}-{rank}",
        logical_id=f"{source}#section",
        text="content",
        chunk_number=rank,
        metadata=DocumentMetadata(source=source),
    )
    return RetrievedChunk(chunk=chunk, similarity_score=0.9, citation_label=f"S{rank}")


def test_hit_rate_at_k() -> None:
    questions = [
        EvaluationQuestion(id="q1", question="q1", relevant_sources=["a.md"]),
        EvaluationQuestion(id="q2", question="q2", relevant_sources=["b.md"]),
    ]
    results = [
        [_result("a.md", 1), _result("c.md", 2)],
        [_result("c.md", 1), _result("d.md", 2)],
    ]
    assert hit_rate_at_k(questions, results, k=2) == 0.5


def test_recall_at_k() -> None:
    questions = [
        EvaluationQuestion(id="q1", question="q1", relevant_sources=["a.md", "b.md"]),
    ]
    results = [[_result("a.md", 1), _result("c.md", 2)]]
    assert recall_at_k(questions, results, k=2) == 0.5


def test_mean_reciprocal_rank() -> None:
    questions = [
        EvaluationQuestion(id="q1", question="q1", relevant_sources=["target.md"]),
    ]
    results = [[_result("other.md", 1), _result("target.md", 2)]]
    assert mean_reciprocal_rank(questions, results) == 0.5
