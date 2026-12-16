"""Tests for evaluation reporting and thresholds."""

from pathlib import Path

from app.config import Settings
from app.evaluation.dataset import EvaluationQuestion, load_evaluation_dataset
from app.evaluation.report import build_evaluation_report, format_text_report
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


def test_threshold_failure_exits_logic() -> None:
    settings = Settings(
        HIT_RATE_AT_1_THRESHOLD=0.99,
        HIT_RATE_AT_5_THRESHOLD=0.99,
        RECALL_AT_5_THRESHOLD=0.99,
        MRR_THRESHOLD=0.99,
    )
    report = evaluate_thresholds(
        settings, {"hit_rate_at_1": 0.5, "hit_rate_at_5": 0.5, "recall_at_5": 0.5, "mrr": 0.5}
    )
    assert not report.passed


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
