"""Relevance matching for evaluation records and retrieved chunks."""

from app.evaluation.dataset import EvaluationQuestion
from app.models.domain import DocumentChunk, RetrievedChunk


def normalize_source(source: str) -> str:
    return source.strip().lower()


def normalize_logical_id(logical_id: str) -> str:
    return logical_id.strip().lower()


def relevant_source_set(question: EvaluationQuestion) -> set[str]:
    return {normalize_source(source) for source in question.relevant_sources}


def is_source_relevant(question: EvaluationQuestion, source: str) -> bool:
    return normalize_source(source) in relevant_source_set(question)


def is_chunk_id_match(expected: str, logical_id: str) -> bool:
    expected_norm = normalize_logical_id(expected)
    actual_norm = normalize_logical_id(logical_id)
    return actual_norm == expected_norm or actual_norm.startswith(f"{expected_norm}-part")


def is_chunk_relevant(question: EvaluationQuestion, chunk: DocumentChunk) -> bool:
    if question.relevant_chunk_ids:
        return any(
            is_chunk_id_match(expected, chunk.logical_id)
            for expected in question.relevant_chunk_ids
        )
    if question.relevant_sources:
        return is_source_relevant(question, chunk.metadata.source)
    return False


def chunk_relevance_grade(question: EvaluationQuestion, chunk: DocumentChunk) -> int:
    logical_id = chunk.logical_id
    for key, grade in question.relevance.items():
        if is_chunk_id_match(key, logical_id):
            return grade
    if is_chunk_relevant(question, chunk):
        return 1
    return 0


def first_relevant_rank(question: EvaluationQuestion, results: list[RetrievedChunk]) -> int | None:
    for rank, result in enumerate(results, start=1):
        if is_chunk_relevant(question, result.chunk):
            return rank
    return None


def first_relevant_source_rank(
    question: EvaluationQuestion, results: list[RetrievedChunk]
) -> int | None:
    for rank, result in enumerate(results, start=1):
        if is_source_relevant(question, result.chunk.metadata.source):
            return rank
    return None
