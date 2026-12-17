"""Tests for missing-evidence metrics."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

from app.evaluation.answerability import empty_retrieval_rate, flagged_rate
from app.evaluation.answers import evaluate_answers
from app.evaluation.dataset import EvaluationQuestion
from app.generation.ollama_client import OllamaError
from app.models.domain import DocumentChunk, DocumentMetadata, RetrievedChunk

KNOWN = EvaluationQuestion(id="k1", question="known?", relevant_sources=["a.md"])
UNKNOWN = EvaluationQuestion(id="u1", question="unknown?", answerable=False)


def _result() -> RetrievedChunk:
    return RetrievedChunk(
        chunk=DocumentChunk(
            id="id-1",
            logical_id="a.md#section",
            text="content",
            chunk_number=1,
            metadata=DocumentMetadata(source="a.md"),
        ),
        similarity_score=0.8,
        citation_label="S1",
    )


def test_returning_documents_for_unanswerable_question_lowers_the_score() -> None:
    assert empty_retrieval_rate([UNKNOWN], [[_result()]], answerable=False) == 0.0
    assert empty_retrieval_rate([UNKNOWN], [[]], answerable=False) == 1.0


def test_flagging_everything_is_visible_as_false_alarms() -> None:
    questions = [KNOWN, UNKNOWN]
    assert flagged_rate(questions, [True, True], answerable=False) == 1.0
    assert flagged_rate(questions, [True, True], answerable=True) == 1.0
    assert flagged_rate(questions, [False, False], answerable=False) == 0.0


def test_failed_generations_are_reported_but_not_scored() -> None:
    generation = MagicMock()
    generation.generate_answer = AsyncMock(
        side_effect=[("answer", False), OllamaError("timed out"), ("no idea", True)]
    )
    retriever = MagicMock()
    retriever.retrieve.return_value = [_result()]
    report = asyncio.run(evaluate_answers([KNOWN, KNOWN, UNKNOWN], retriever, generation))
    assert report["errors"] == 1
    assert report["answerable_scored"] == 1
    assert report["false_alarm_rate"] == 0.0
    assert report["missing_evidence_detection_rate"] == 1.0
    assert report["per_question"][1]["error"] == "timed out"
