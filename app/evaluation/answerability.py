"""Metrics for whether the system admits that evidence is missing."""

from app.evaluation.dataset import EvaluationQuestion
from app.models.domain import RetrievedChunk


def empty_retrieval_rate(
    questions: list[EvaluationQuestion],
    results_per_question: list[list[RetrievedChunk]],
    answerable: bool,
) -> float:
    """Share of answerable (or unanswerable) questions that retrieved nothing.

    High is good for unanswerable questions and bad for answerable ones.
    """
    selected = [
        results
        for question, results in zip(questions, results_per_question, strict=True)
        if question.answerable == answerable
    ]
    if not selected:
        return 0.0
    return sum(1 for results in selected if not results) / len(selected)


def flagged_rate(
    questions: list[EvaluationQuestion],
    flagged: list[bool],
    answerable: bool,
) -> float:
    """Share of answerable (or unanswerable) questions flagged as insufficient evidence.

    For unanswerable questions this is the detection rate; for answerable ones it
    is the false-alarm rate. Report both: a system that flags everything scores
    perfectly on the first and fails the second.
    """
    selected = [
        flag
        for question, flag in zip(questions, flagged, strict=True)
        if question.answerable == answerable
    ]
    if not selected:
        return 0.0
    return sum(selected) / len(selected)
