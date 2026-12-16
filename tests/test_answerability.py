"""Tests for unanswerable evaluation questions."""

from app.evaluation.answerability import answerability_accuracy, false_evidence_rate
from app.evaluation.dataset import EvaluationQuestion
from app.evaluation.relevance import is_chunk_relevant
from app.models.domain import DocumentChunk, DocumentMetadata, RetrievedChunk


def _result(source: str, logical_id: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk=DocumentChunk(
            id="id-1",
            logical_id=logical_id,
            text="content",
            chunk_number=1,
            metadata=DocumentMetadata(source=source),
        ),
        similarity_score=0.8,
        citation_label="S1",
    )


def test_unanswerable_with_irrelevant_retrieval_is_correct() -> None:
    question = EvaluationQuestion(
        id="u1",
        question="unknown?",
        answerable=False,
        expected_behavior="insufficient_evidence",
    )
    results = [
        [_result("distractors/ecs-autoscaling.md", "distractors/ecs-autoscaling.md#overview")]
    ]
    assert answerability_accuracy([question], results) == 1.0
    assert false_evidence_rate([question], results) == 0.0


def test_unanswerable_marked_relevant_is_false_evidence() -> None:
    question = EvaluationQuestion(
        id="u2",
        question="unknown?",
        answerable=False,
        relevant_sources=["scaling-postmortem.md"],
        expected_behavior="insufficient_evidence",
    )
    results = [[_result("scaling-postmortem.md", "scaling-postmortem.md#root-cause")]]
    assert is_chunk_relevant(question, results[0][0].chunk)
    assert false_evidence_rate([question], results) == 1.0
