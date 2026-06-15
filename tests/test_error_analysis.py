"""Tests for retrieval failure taxonomy."""

from app.evaluation.dataset import EvaluationQuestion
from app.evaluation.error_analysis import FailureMode, classify_answerable_failure
from app.models.domain import DocumentChunk, DocumentMetadata, RetrievedChunk


def _chunk(source: str, logical_id: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk=DocumentChunk(
            id="id-1",
            logical_id=logical_id,
            text="sample",
            chunk_number=1,
            metadata=DocumentMetadata(source=source),
        ),
        similarity_score=0.9,
        citation_label="S1",
    )


def _question(**kwargs: object) -> EvaluationQuestion:
    defaults = {
        "id": "q-1",
        "question": "test?",
        "answerable": True,
        "relevant_sources": ["keda-runbook.md"],
        "relevant_chunk_ids": ["keda-runbook.md#replica-oscillation"],
    }
    defaults.update(kwargs)
    return EvaluationQuestion.model_validate(defaults)


def test_correct_when_expected_chunk_in_top_k() -> None:
    results = [
        _chunk("keda-runbook.md", "keda-runbook.md#replica-oscillation"),
        _chunk("other.md", "other.md#section"),
    ]
    analysis = classify_answerable_failure(_question(), results)
    assert analysis.failure_mode == FailureMode.CORRECT


def test_wrong_section_when_source_present_but_not_chunk() -> None:
    results = [
        _chunk("keda-runbook.md", "keda-runbook.md#what-happened"),
        _chunk("keda-runbook.md", "keda-runbook.md#timeline"),
        _chunk("other.md", "other.md#section"),
    ]
    analysis = classify_answerable_failure(_question(), results)
    assert analysis.failure_mode == FailureMode.WRONG_SECTION


def test_wrong_source_when_no_expected_file() -> None:
    results = [_chunk("distractors/ecs-autoscaling.md", "distractors/ecs-autoscaling.md#overview")]
    analysis = classify_answerable_failure(_question(), results)
    assert analysis.failure_mode == FailureMode.WRONG_SOURCE


def test_version_confusion_when_v1_ranked_instead_of_current() -> None:
    results = [_chunk("keda-runbook-v1.md", "keda-runbook-v1.md#replica-oscillation")]
    analysis = classify_answerable_failure(_question(), results)
    assert analysis.failure_mode == FailureMode.VERSION_CONFUSION


def test_stale_chunk_id_detected() -> None:
    results = [_chunk("keda-runbook.md", "d28cc891-258e-2ad9-d8a1-86c1bb82c9d3")]
    analysis = classify_answerable_failure(_question(), results)
    assert analysis.failure_mode == FailureMode.STALE_CHUNK_ID


def test_empty_retrieval() -> None:
    analysis = classify_answerable_failure(_question(), [])
    assert analysis.failure_mode == FailureMode.EMPTY_RETRIEVAL
