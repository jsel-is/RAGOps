"""Failure taxonomy for retrieval evaluation reports."""

from dataclasses import dataclass
from enum import StrEnum

from app.evaluation.dataset import EvaluationQuestion
from app.evaluation.relevance import (
    first_relevant_rank,
    first_relevant_source_rank,
    is_chunk_relevant,
    is_source_relevant,
    normalize_source,
    relevant_source_set,
)
from app.models.domain import RetrievedChunk


class FailureMode(StrEnum):
    """Retrieval failure categories for answerable questions."""

    CORRECT = "correct"
    WRONG_SECTION = "wrong_section"
    WRONG_SOURCE = "wrong_source"
    VERSION_CONFUSION = "version_confusion"
    STALE_CHUNK_ID = "stale_chunk_id"
    EMPTY_RETRIEVAL = "empty_retrieval"


@dataclass(frozen=True)
class QueryFailureAnalysis:
    question_id: str
    answerable: bool
    failure_mode: FailureMode | None
    source_hit_at_5: bool
    chunk_hit_at_5: bool
    top_retrieved_source: str | None
    top_retrieved_logical_id: str | None
    notes: str


def _is_stale_logical_id(logical_id: str) -> bool:
    """Legacy chunks used raw UUIDs before section-based logical IDs."""
    return "#" not in logical_id and len(logical_id) >= 32


def _is_deprecated_source(source: str) -> bool:
    lowered = source.lower()
    return "v1" in lowered or "legacy" in lowered or "deprecated" in lowered


def _related_deprecated_source_retrieved(
    question: EvaluationQuestion,
    top_k: list[RetrievedChunk],
) -> bool:
    """True when a superseded doc (v1/legacy) appears but the current source does not."""
    expected = relevant_source_set(question)
    retrieved_sources = {normalize_source(r.chunk.metadata.source) for r in top_k}
    if expected & retrieved_sources:
        return False

    for result in top_k:
        source = normalize_source(result.chunk.metadata.source)
        if not _is_deprecated_source(source):
            continue
        base = source.replace("-v1", "").replace("_v1", "").replace("/legacy-", "/")
        if any(exp.startswith(base) or base in exp for exp in expected):
            return True
    return False


def classify_answerable_failure(
    question: EvaluationQuestion,
    results: list[RetrievedChunk],
    k: int = 5,
) -> QueryFailureAnalysis:
    top_k = results[:k]
    source_hit = any(
        is_source_relevant(question, result.chunk.metadata.source) for result in top_k
    )
    chunk_hit = any(is_chunk_relevant(question, result.chunk) for result in top_k)

    top_source = top_k[0].chunk.metadata.source if top_k else None
    top_logical_id = top_k[0].chunk.logical_id if top_k else None

    if chunk_hit:
        return QueryFailureAnalysis(
            question_id=question.id,
            answerable=True,
            failure_mode=FailureMode.CORRECT,
            source_hit_at_5=source_hit,
            chunk_hit_at_5=True,
            top_retrieved_source=top_source,
            top_retrieved_logical_id=top_logical_id,
            notes="Expected chunk retrieved in top-k.",
        )

    if not top_k:
        return QueryFailureAnalysis(
            question_id=question.id,
            answerable=True,
            failure_mode=FailureMode.EMPTY_RETRIEVAL,
            source_hit_at_5=False,
            chunk_hit_at_5=False,
            top_retrieved_source=None,
            top_retrieved_logical_id=None,
            notes="Retriever returned no chunks.",
        )

    stale_in_top_k = any(_is_stale_logical_id(result.chunk.logical_id) for result in top_k)
    if stale_in_top_k:
        return QueryFailureAnalysis(
            question_id=question.id,
            answerable=True,
            failure_mode=FailureMode.STALE_CHUNK_ID,
            source_hit_at_5=source_hit,
            chunk_hit_at_5=False,
            top_retrieved_source=top_source,
            top_retrieved_logical_id=top_logical_id,
            notes="Top-k contains legacy UUID logical_id chunks; re-ingest with force=true.",
        )

    if _related_deprecated_source_retrieved(question, top_k):
        return QueryFailureAnalysis(
            question_id=question.id,
            answerable=True,
            failure_mode=FailureMode.VERSION_CONFUSION,
            source_hit_at_5=False,
            chunk_hit_at_5=False,
            top_retrieved_source=top_source,
            top_retrieved_logical_id=top_logical_id,
            notes="Superseded document ranked; current source absent from top-k.",
        )

    if source_hit:
        first_source_rank = first_relevant_source_rank(question, results)
        first_chunk_rank = first_relevant_rank(question, results)
        return QueryFailureAnalysis(
            question_id=question.id,
            answerable=True,
            failure_mode=FailureMode.WRONG_SECTION,
            source_hit_at_5=True,
            chunk_hit_at_5=False,
            top_retrieved_source=top_source,
            top_retrieved_logical_id=top_logical_id,
            notes=(
                f"Correct file in top-{k} but wrong section ranked first "
                f"(source rank {first_source_rank or '-'}, chunk rank {first_chunk_rank or '-'})."
            ),
        )

    return QueryFailureAnalysis(
        question_id=question.id,
        answerable=True,
        failure_mode=FailureMode.WRONG_SOURCE,
        source_hit_at_5=False,
        chunk_hit_at_5=False,
        top_retrieved_source=top_source,
        top_retrieved_logical_id=top_logical_id,
        notes="No expected source document in top-k.",
    )


def analyze_failures(
    questions: list[EvaluationQuestion],
    results_per_question: list[list[RetrievedChunk]],
    k: int = 5,
) -> dict[str, object]:
    analyses: list[QueryFailureAnalysis] = []

    for question, results in zip(questions, results_per_question, strict=True):
        if not question.answerable:
            continue
        analyses.append(classify_answerable_failure(question, results, k=k))

    counts: dict[str, int] = {mode.value: 0 for mode in FailureMode}
    for analysis in analyses:
        if analysis.failure_mode is not None:
            counts[analysis.failure_mode.value] += 1

    total_answerable = len(analyses)
    failures = [item for item in analyses if item.failure_mode != FailureMode.CORRECT]

    return {
        "total_answerable": total_answerable,
        "correct": counts[FailureMode.CORRECT.value],
        "failure_counts": {
            key: value for key, value in counts.items() if key != FailureMode.CORRECT.value
        },
        "failure_rate": (
            (total_answerable - counts[FailureMode.CORRECT.value]) / total_answerable
            if total_answerable
            else 0.0
        ),
        "dominant_failure": _dominant_failure(counts),
        "failures": [
            {
                "question_id": item.question_id,
                "failure_mode": item.failure_mode.value if item.failure_mode else None,
                "top_retrieved_source": item.top_retrieved_source,
                "top_retrieved_logical_id": item.top_retrieved_logical_id,
                "notes": item.notes,
            }
            for item in failures
        ],
    }


def _dominant_failure(counts: dict[str, int]) -> str | None:
    failure_counts = {
        mode: count
        for mode, count in counts.items()
        if mode != FailureMode.CORRECT.value and count > 0
    }
    if not failure_counts:
        return None
    return max(failure_counts, key=failure_counts.get)  # type: ignore[arg-type]


def format_error_analysis_section(analysis: dict[str, object], k: int = 5) -> list[str]:
    lines = [
        "Failure analysis (answerable questions only)",
        f"  Correct (chunk Hit@{k}): {analysis['correct']}/{analysis['total_answerable']}",
        f"  Failure rate: {analysis['failure_rate']:.3f}",
    ]
    dominant = analysis.get("dominant_failure")
    if dominant:
        lines.append(f"  Dominant failure mode: {dominant}")

    failure_counts = analysis.get("failure_counts", {})
    if isinstance(failure_counts, dict) and failure_counts:
        lines.append("  Breakdown:")
        for mode, count in sorted(failure_counts.items()):
            if count:
                lines.append(f"    {mode}: {count}")

    failures = analysis.get("failures", [])
    if isinstance(failures, list) and failures:
        lines.append("  Sample failures (first 5):")
        for item in failures[:5]:
            if not isinstance(item, dict):
                continue
            lines.append(
                f"    [{item.get('failure_mode')}] {item.get('question_id')}: {item.get('notes')}"
            )

    return lines
