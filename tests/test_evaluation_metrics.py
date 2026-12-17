"""Tests for retrieval evaluation metrics."""

from app.evaluation.dataset import EvaluationQuestion
from app.evaluation.metrics import (
    hit_rate_at_k,
    max_source_concentration,
    mean_reciprocal_rank,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    unique_sources_in_top_k,
)
from app.models.domain import DocumentChunk, DocumentMetadata, RetrievedChunk


def _result(
    source: str,
    logical_id: str,
    rank: int,
    score: float = 0.9,
) -> RetrievedChunk:
    chunk = DocumentChunk(
        id=f"id-{rank}",
        logical_id=logical_id,
        text=f"content-{rank}",
        chunk_number=rank,
        metadata=DocumentMetadata(source=source),
    )
    return RetrievedChunk(chunk=chunk, similarity_score=score, citation_label=f"S{rank}")


def test_hit_rate_at_1_relevant_first() -> None:
    questions = [EvaluationQuestion(id="q1", question="q", relevant_sources=["a.md"])]
    results = [[_result("a.md", "a.md#section", 1)]]
    assert hit_rate_at_k(questions, results, k=1, chunk_level=False) == 1.0


def test_hit_rate_at_1_relevant_second() -> None:
    questions = [EvaluationQuestion(id="q1", question="q", relevant_sources=["a.md"])]
    results = [[_result("b.md", "b.md#section", 1), _result("a.md", "a.md#section", 2)]]
    assert hit_rate_at_k(questions, results, k=1, chunk_level=False) == 0.0


def test_hit_rate_at_1_no_relevant() -> None:
    questions = [EvaluationQuestion(id="q1", question="q", relevant_sources=["a.md"])]
    results = [[_result("b.md", "b.md#section", 1)]]
    assert hit_rate_at_k(questions, results, k=1, chunk_level=False) == 0.0


def test_hit_rate_at_1_multiple_relevant_sources() -> None:
    questions = [EvaluationQuestion(id="q1", question="q", relevant_sources=["a.md", "b.md"])]
    results = [[_result("a.md", "a.md#section", 1)]]
    assert hit_rate_at_k(questions, results, k=1, chunk_level=False) == 1.0


def test_chunk_level_hit_requires_matching_chunk_id() -> None:
    question = EvaluationQuestion(
        id="q1",
        question="q",
        relevant_sources=["a.md"],
        relevant_chunk_ids=["a.md#target"],
    )
    results = [[_result("a.md", "a.md#other", 1)]]
    assert hit_rate_at_k([question], results, k=1, chunk_level=True) == 0.0


def test_precision_source_level_ignores_duplicate_sources() -> None:
    question = EvaluationQuestion(id="q1", question="q", relevant_sources=["a.md"])
    results = [
        [
            _result("a.md", "a.md#one", 1),
            _result("a.md", "a.md#two", 2),
            _result("b.md", "b.md#three", 3),
        ]
    ]
    assert precision_at_k([question], results, k=3, chunk_level=False) == 1 / 2


def test_precision_chunk_level_counts_duplicates() -> None:
    question = EvaluationQuestion(
        id="q1",
        question="q",
        relevant_sources=["a.md"],
        relevant_chunk_ids=["a.md#one", "a.md#two"],
    )
    results = [[_result("a.md", "a.md#one", 1), _result("a.md", "a.md#two", 2)]]
    assert precision_at_k([question], results, k=2, chunk_level=True) == 1.0


def test_ndcg_ideal_ranking() -> None:
    question = EvaluationQuestion(
        id="q1",
        question="q",
        relevant_sources=["a.md"],
        relevance={"a.md#high": 3, "b.md#low": 1},
    )
    results = [[_result("a.md", "a.md#high", 1), _result("b.md", "b.md#low", 2)]]
    assert ndcg_at_k([question], results, k=2) == 1.0


def test_ndcg_reversed_ranking() -> None:
    question = EvaluationQuestion(
        id="q1",
        question="q",
        relevant_sources=["a.md"],
        relevance={"a.md#high": 3, "b.md#low": 1},
    )
    results = [[_result("b.md", "b.md#low", 1), _result("a.md", "a.md#high", 2)]]
    score = ndcg_at_k([question], results, k=2)
    assert score < 1.0


def test_ndcg_no_relevant_items() -> None:
    question = EvaluationQuestion(id="q1", question="q", relevant_sources=["a.md"])
    results = [[_result("b.md", "b.md#low", 1)]]
    assert ndcg_at_k([question], results, k=1) == 0.0


def test_ndcg_penalizes_missing_relevant_chunk() -> None:
    question = EvaluationQuestion(
        id="q1", question="q", relevant_sources=["a.md"], relevance={"a.md#high": 3, "b.md#low": 1}
    )
    question_results = [_result("b.md", "b.md#low", 1)]
    assert ndcg_at_k([question], [question_results], k=2) < 0.5


def test_ndcg_credits_each_label_once() -> None:
    question = EvaluationQuestion(id="q1", question="q", relevant_chunk_ids=["a.md#x"])
    results = [[_result("a.md", "a.md#x-part1", 1), _result("a.md", "a.md#x-part2", 2)]]
    assert ndcg_at_k([question], results, k=2) == 1.0


def test_recall_at_k_chunk_level() -> None:
    question = EvaluationQuestion(
        id="q1",
        question="q",
        relevant_sources=["a.md"],
        relevant_chunk_ids=["a.md#one", "a.md#two"],
    )
    results = [[_result("a.md", "a.md#one", 1)]]
    assert recall_at_k([question], results, k=2, chunk_level=True) == 0.5


def test_mrr_chunk_level() -> None:
    question = EvaluationQuestion(
        id="q1",
        question="q",
        relevant_sources=["a.md"],
        relevant_chunk_ids=["a.md#target"],
    )
    results = [[_result("b.md", "b.md#other", 1), _result("a.md", "a.md#target", 2)]]
    assert mean_reciprocal_rank([question], results, chunk_level=True) == 0.5


def test_unique_sources_and_concentration() -> None:
    results = [
        _result("keda-runbook.md", "keda-runbook.md#one", 1),
        _result("keda-runbook.md", "keda-runbook.md#two", 2),
        _result("keda-runbook.md", "keda-runbook.md#three", 3),
        _result("scaling-postmortem.md", "scaling-postmortem.md#root", 4),
        _result("keda-runbook.md", "keda-runbook.md#four", 5),
    ]
    assert unique_sources_in_top_k(results, k=5) == 2
    assert max_source_concentration(results, k=5) == 0.8
