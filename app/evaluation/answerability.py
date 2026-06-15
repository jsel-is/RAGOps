"""Answerability evaluation metrics."""

from app.evaluation.dataset import EvaluationQuestion
from app.evaluation.relevance import is_chunk_relevant
from app.models.domain import RetrievedChunk


def answerability_accuracy(
    questions: list[EvaluationQuestion],
    results_per_question: list[list[RetrievedChunk]],
) -> float:
    pairs = [
        (question, results)
        for question, results in zip(questions, results_per_question, strict=True)
        if not question.answerable
    ]
    if not pairs:
        return 1.0

    correct = sum(
        1
        for question, results in pairs
        if not any(is_chunk_relevant(question, result.chunk) for result in results)
    )
    return correct / len(pairs)


def false_evidence_rate(
    questions: list[EvaluationQuestion],
    results_per_question: list[list[RetrievedChunk]],
) -> float:
    pairs = [
        (question, results)
        for question, results in zip(questions, results_per_question, strict=True)
        if not question.answerable
    ]
    if not pairs:
        return 0.0

    false_count = sum(
        1
        for question, results in pairs
        if any(is_chunk_relevant(question, result.chunk) for result in results)
    )
    return false_count / len(pairs)


def empty_retrieval_rate(results_per_question: list[list[RetrievedChunk]]) -> float:
    if not results_per_question:
        return 0.0
    empty = sum(1 for results in results_per_question if not results)
    return empty / len(results_per_question)
