"""Tests for evaluation reporting and thresholds."""

from pathlib import Path

from app.config import Settings
from app.evaluation.dataset import EvaluationQuestion, load_evaluation_dataset
from app.evaluation.report import (
    aggregate_metrics,
    build_evaluation_report,
    format_text_report,
)
from app.evaluation.thresholds import evaluate_thresholds
from app.models.domain import DocumentChunk, DocumentMetadata, RetrievedChunk


def _result(source: str, logical_id: str, rank: int) -> RetrievedChunk:
    return RetrievedChunk(
        chunk=DocumentChunk(
            id=f"id-{rank}",
            logical_id=logical_id,
            text="content",
            chunk_number=rank,
            metadata=DocumentMetadata(source=source),
        ),
        similarity_score=0.9,
        citation_label=f"S{rank}",
    )


def _metrics(value: float) -> dict[str, float]:
    names = ("source_hit_rate_at_1", "source_hit_rate_at_5", "source_mrr", "chunk_hit_rate_at_5")
    return dict.fromkeys(names, value)


def test_threshold_failure_exits_logic() -> None:
    report = evaluate_thresholds(Settings(CHUNK_HIT_AT_5_THRESHOLD=0.99), _metrics(0.98))
    assert [result.name for result in report.results if not result.passed] == [
        "chunk_hit_rate_at_5"
    ]


def test_missing_metric_fails_threshold() -> None:
    assert not evaluate_thresholds(Settings(), {}).passed


def test_unanswerable_questions_do_not_lower_relevance_metrics() -> None:
    questions = [
        EvaluationQuestion(id="q1", question="known?", relevant_sources=["a.md"]),
        EvaluationQuestion(id="u1", question="unknown?", answerable=False),
    ]
    results = [[_result("a.md", "a.md#section", 1)], [_result("b.md", "b.md#section", 1)]]
    metrics = aggregate_metrics(questions, results, k=5)
    assert metrics["source_hit_rate_at_5"] == 1.0
    assert metrics["source_mrr"] == 1.0
    assert metrics["unanswerable_empty_retrieval_rate"] == 0.0


def test_hit_rate_at_1_separates_source_from_chunk() -> None:
    question = EvaluationQuestion(
        id="q1", question="?", relevant_sources=["a.md"], relevant_chunk_ids=["a.md#right"]
    )
    metrics = aggregate_metrics([question], [[_result("a.md", "a.md#wrong", 1)]], k=5)
    assert metrics["source_hit_rate_at_1"] == 1.0
    assert metrics["chunk_hit_rate_at_1"] == 0.0


def test_json_report_structure() -> None:
    settings = Settings(RETRIEVAL_TOP_K=2)
    questions = [
        EvaluationQuestion(id="q1", question="test?", relevant_sources=["a.md"]),
    ]
    results = [[_result("a.md", "a.md#section", 1)]]
    report = build_evaluation_report(settings, questions, results)
    assert report["overall_pass"] is True
    assert report["per_query"][0]["question_id"] == "q1"
    assert "aggregate_metrics" in report


def test_format_text_report_contains_metrics() -> None:
    settings = Settings(RETRIEVAL_TOP_K=1)
    questions = [EvaluationQuestion(id="q1", question="test?", relevant_sources=["a.md"])]
    results = [[_result("a.md", "a.md#section", 1)]]
    report = build_evaluation_report(settings, questions, results)
    text = format_text_report(report)
    assert "Hit Rate@1" in text
    assert "nDCG@5" in text


def test_load_evaluation_dataset() -> None:
    questions = load_evaluation_dataset(Path("evaluation_data/questions.json"))
    assert len(questions) >= 50
