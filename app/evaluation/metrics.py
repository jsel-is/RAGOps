"""Pure retrieval evaluation metrics."""

import math

from app.evaluation.dataset import EvaluationQuestion
from app.evaluation.relevance import (
    first_relevant_rank,
    first_relevant_source_rank,
    is_chunk_id_match,
    is_chunk_relevant,
    is_source_relevant,
    normalize_source,
    relevant_source_set,
)
from app.models.domain import RetrievedChunk


def hit_rate_at_k(
    questions: list[EvaluationQuestion],
    results_per_question: list[list[RetrievedChunk]],
    k: int,
    chunk_level: bool = False,
) -> float:
    if not questions:
        return 0.0

    hits = 0
    for question, results in zip(questions, results_per_question, strict=True):
        top_k = results[:k]
        if chunk_level and question.relevant_chunk_ids:
            if any(is_chunk_relevant(question, result.chunk) for result in top_k):
                hits += 1
        else:
            retrieved_sources = {normalize_source(r.chunk.metadata.source) for r in top_k}
            if relevant_source_set(question) & retrieved_sources:
                hits += 1

    return hits / len(questions)


def recall_at_k(
    questions: list[EvaluationQuestion],
    results_per_question: list[list[RetrievedChunk]],
    k: int,
    chunk_level: bool = False,
) -> float:
    if not questions:
        return 0.0

    recalls: list[float] = []
    for question, results in zip(questions, results_per_question, strict=True):
        top_k = results[:k]
        if chunk_level and question.relevant_chunk_ids:
            found = sum(
                1
                for expected_id in question.relevant_chunk_ids
                if any(is_chunk_id_match(expected_id, result.chunk.logical_id) for result in top_k)
            )
            recalls.append(found / len(question.relevant_chunk_ids))
        else:
            retrieved_sources = {normalize_source(r.chunk.metadata.source) for r in top_k}
            relevant = relevant_source_set(question)
            found = len(relevant & retrieved_sources)
            recalls.append(found / len(relevant) if relevant else 0.0)

    return sum(recalls) / len(recalls)


def precision_at_k(
    questions: list[EvaluationQuestion],
    results_per_question: list[list[RetrievedChunk]],
    k: int,
    chunk_level: bool = False,
) -> float:
    if not questions:
        return 0.0

    scores: list[float] = []
    for question, results in zip(questions, results_per_question, strict=True):
        top_k = results[:k]
        if not top_k:
            scores.append(0.0)
            continue

        if chunk_level:
            relevant_count = sum(1 for result in top_k if is_chunk_relevant(question, result.chunk))
            scores.append(relevant_count / min(k, len(top_k)))
        else:
            unique_sources: list[str] = []
            for result in top_k:
                source = normalize_source(result.chunk.metadata.source)
                if source not in unique_sources:
                    unique_sources.append(source)
            relevant_unique = sum(
                1 for source in unique_sources if is_source_relevant(question, source)
            )
            scores.append(relevant_unique / min(k, len(unique_sources)))

    return sum(scores) / len(scores)


def mean_reciprocal_rank(
    questions: list[EvaluationQuestion],
    results_per_question: list[list[RetrievedChunk]],
    chunk_level: bool = False,
) -> float:
    if not questions:
        return 0.0

    rr_sum = 0.0
    for question, results in zip(questions, results_per_question, strict=True):
        if chunk_level and question.relevant_chunk_ids:
            rank = first_relevant_rank(question, results)
        else:
            rank = first_relevant_source_rank(question, results)
        rr_sum += (1.0 / rank) if rank is not None else 0.0

    return rr_sum / len(questions)


def _dcg(relevances: list[int], k: int) -> float:
    total = 0.0
    for index, rel in enumerate(relevances[:k], start=1):
        total += rel / math.log2(index + 1)
    return total


def _label_grades(question: EvaluationQuestion) -> dict[str, int]:
    """Grade of every labelled chunk (ungraded labels count as 1)."""
    grades = dict.fromkeys(question.relevant_chunk_ids, 1)
    grades.update(question.relevance)
    return grades


def ndcg_at_k(
    questions: list[EvaluationQuestion],
    results_per_question: list[list[RetrievedChunk]],
    k: int,
) -> float:
    """nDCG against the labels, so relevant chunks that were missed lower the score.

    Each label is credited once, at its best rank. Questions without chunk
    labels are skipped because they have no ideal ranking.
    """
    scores: list[float] = []
    for question, results in zip(questions, results_per_question, strict=True):
        remaining = _label_grades(question)
        idcg = _dcg(sorted(remaining.values(), reverse=True), k)
        if idcg == 0:
            continue
        gained: list[int] = []
        for result in results[:k]:
            match = next(
                (key for key in remaining if is_chunk_id_match(key, result.chunk.logical_id)),
                None,
            )
            gained.append(remaining.pop(match) if match is not None else 0)
        scores.append(_dcg(gained, k) / idcg)

    return sum(scores) / len(scores) if scores else 0.0


def unique_sources_in_top_k(results: list[RetrievedChunk], k: int) -> int:
    sources: set[str] = set()
    for result in results[:k]:
        sources.add(normalize_source(result.chunk.metadata.source))
    return len(sources)


def max_source_concentration(results: list[RetrievedChunk], k: int) -> float:
    top_k = results[:k]
    if not top_k:
        return 0.0
    counts: dict[str, int] = {}
    for result in top_k:
        source = normalize_source(result.chunk.metadata.source)
        counts[source] = counts.get(source, 0) + 1
    return max(counts.values()) / len(top_k)


def average_unique_sources(results_per_question: list[list[RetrievedChunk]], k: int) -> float:
    if not results_per_question:
        return 0.0
    total = sum(unique_sources_in_top_k(results, k) for results in results_per_question)
    return total / len(results_per_question)


def average_max_source_concentration(
    results_per_question: list[list[RetrievedChunk]], k: int
) -> float:
    if not results_per_question:
        return 0.0
    total = sum(max_source_concentration(results, k) for results in results_per_question)
    return total / len(results_per_question)
