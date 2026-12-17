"""Evaluation report building and formatting."""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from app.config import Settings
from app.evaluation.answerability import empty_retrieval_rate
from app.evaluation.dataset import EvaluationQuestion
from app.evaluation.error_analysis import analyze_failures, format_error_analysis_section
from app.evaluation.metrics import (
    average_max_source_concentration,
    average_unique_sources,
    hit_rate_at_k,
    mean_reciprocal_rank,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
)
from app.evaluation.relevance import (
    first_relevant_rank,
    is_chunk_relevant,
    is_source_relevant,
)
from app.evaluation.thresholds import evaluate_thresholds
from app.models.domain import RetrievedChunk


@dataclass(frozen=True)
class RetrievedItemReport:
    rank: int
    source: str
    logical_id: str
    score: float
    source_relevant: bool
    chunk_relevant: bool


@dataclass(frozen=True)
class QueryEvaluationResult:
    question_id: str
    question: str
    answerable: bool
    expected_sources: list[str]
    expected_chunks: list[str]
    retrieved: list[RetrievedItemReport]
    first_relevant_rank: int | None
    hit_at_1: bool
    hit_at_5: bool
    reciprocal_rank: float
    precision_at_5: float


def build_query_result(
    question: EvaluationQuestion,
    results: list[RetrievedChunk],
    k: int = 5,
) -> QueryEvaluationResult:
    retrieved_reports: list[RetrievedItemReport] = []
    for rank, result in enumerate(results[:k], start=1):
        retrieved_reports.append(
            RetrievedItemReport(
                rank=rank,
                source=result.chunk.metadata.source,
                logical_id=result.chunk.logical_id,
                score=result.similarity_score,
                source_relevant=is_source_relevant(question, result.chunk.metadata.source),
                chunk_relevant=is_chunk_relevant(question, result.chunk),
            )
        )

    first_rank = first_relevant_rank(question, results)
    hit_at_1 = bool(results) and is_chunk_relevant(question, results[0].chunk)
    hit_at_5 = any(is_chunk_relevant(question, result.chunk) for result in results[:k])
    reciprocal_rank = (1.0 / first_rank) if first_rank is not None else 0.0

    top_k = results[:k]
    if top_k:
        relevant_chunks = sum(1 for result in top_k if is_chunk_relevant(question, result.chunk))
        precision = relevant_chunks / min(k, len(top_k))
    else:
        precision = 0.0

    return QueryEvaluationResult(
        question_id=question.id,
        question=question.question,
        answerable=question.answerable,
        expected_sources=question.relevant_sources,
        expected_chunks=question.relevant_chunk_ids,
        retrieved=retrieved_reports,
        first_relevant_rank=first_rank,
        hit_at_1=hit_at_1,
        hit_at_5=hit_at_5,
        reciprocal_rank=reciprocal_rank,
        precision_at_5=precision,
    )


def aggregate_metrics(
    questions: list[EvaluationQuestion],
    results_per_question: list[list[RetrievedChunk]],
    k: int,
) -> dict[str, float]:
    """Compute retrieval metrics.

    Relevance metrics cover answerable questions only: unanswerable ones have no
    relevant documents, so including them would count as guaranteed misses.
    """
    pairs = [
        (question, results)
        for question, results in zip(questions, results_per_question, strict=True)
        if question.answerable
    ]
    answerable = [question for question, _ in pairs]
    retrieved = [results for _, results in pairs]

    metrics: dict[str, float] = {}
    for level, chunk_level in (("source", False), ("chunk", True)):
        metrics[f"{level}_hit_rate_at_1"] = hit_rate_at_k(answerable, retrieved, 1, chunk_level)
        metrics[f"{level}_hit_rate_at_5"] = hit_rate_at_k(answerable, retrieved, k, chunk_level)
        metrics[f"{level}_recall_at_5"] = recall_at_k(answerable, retrieved, k, chunk_level)
        metrics[f"{level}_precision_at_5"] = precision_at_k(answerable, retrieved, k, chunk_level)
        metrics[f"{level}_mrr"] = mean_reciprocal_rank(answerable, retrieved, chunk_level)

    return {
        **metrics,
        "ndcg_at_5": ndcg_at_k(answerable, retrieved, k),
        "avg_unique_sources_at_5": average_unique_sources(retrieved, k),
        "avg_max_source_concentration_at_5": average_max_source_concentration(retrieved, k),
        "answerable_empty_retrieval_rate": empty_retrieval_rate(
            questions, results_per_question, answerable=True
        ),
        "unanswerable_empty_retrieval_rate": empty_retrieval_rate(
            questions, results_per_question, answerable=False
        ),
    }


def build_evaluation_report(
    settings: Settings,
    questions: list[EvaluationQuestion],
    results_per_question: list[list[RetrievedChunk]],
) -> dict[str, Any]:
    k = settings.retrieval_top_k
    metrics = aggregate_metrics(questions, results_per_question, k)
    error_analysis = analyze_failures(questions, results_per_question, k=k)
    failure_counts = error_analysis.get("failure_counts", {})
    stale_failures = 0
    if isinstance(failure_counts, dict):
        stale_failures = int(failure_counts.get("stale_chunk_id", 0))
    metrics["stale_chunk_failures"] = float(stale_failures)
    threshold_report = evaluate_thresholds(settings, metrics)
    query_results = [
        build_query_result(question, results, k=k)
        for question, results in zip(questions, results_per_question, strict=True)
    ]

    return {
        "timestamp": datetime.now(UTC).isoformat(),
        "configuration": {
            "embedding_model": settings.embedding_model,
            "collection_name": settings.qdrant_collection,
            "retrieval_top_k": settings.retrieval_top_k,
            "retrieval_candidate_k": settings.retrieval_candidate_k,
            "max_chunks_per_source": settings.max_chunks_per_source,
            "minimum_similarity_score": settings.minimum_similarity_score,
            "answerable_questions": sum(1 for question in questions if question.answerable),
            "unanswerable_questions": sum(1 for q in questions if not q.answerable),
        },
        "aggregate_metrics": metrics,
        "error_analysis": error_analysis,
        "threshold_results": [asdict(item) for item in threshold_report.results],
        "overall_pass": threshold_report.passed,
        "per_query": [asdict(item) for item in query_results],
    }


def format_text_report(report: dict[str, Any]) -> str:
    lines: list[str] = []
    config = report["configuration"]
    metrics = report["aggregate_metrics"]
    k = config["retrieval_top_k"]

    lines.append(f"RAGOps Retrieval Evaluation (k={k})")
    lines.append("=" * 60)

    for query in report["per_query"]:
        lines.append(f"Question ID: {query['question_id']}")
        lines.append(f"Question: {query['question']}")
        lines.append(f"Answerable: {'yes' if query['answerable'] else 'no'}")
        if query["expected_sources"]:
            lines.append("Expected sources:")
            for source in query["expected_sources"]:
                lines.append(f"- {source}")
        if query["expected_chunks"]:
            lines.append("Expected chunks:")
            for chunk_id in query["expected_chunks"]:
                lines.append(f"- {chunk_id}")
        lines.append("Retrieved:")
        for item in query["retrieved"]:
            relevant = "yes" if item["chunk_relevant"] else "no"
            lines.append(
                f"{item['rank']}. {item['logical_id']} "
                f"score={item['score']:.2f} relevant={relevant}"
            )
        lines.append(f"First relevant rank: {query['first_relevant_rank'] or '-'}")
        lines.append(f"Hit@1: {'yes' if query['hit_at_1'] else 'no'}")
        lines.append(f"Hit@5: {'yes' if query['hit_at_5'] else 'no'}")
        lines.append(f"Reciprocal rank: {query['reciprocal_rank']:.3f}")
        lines.append(f"Precision@5: {query['precision_at_5']:.3f}")
        lines.append("")

    lines.append("=" * 60)
    lines.append(
        f"Relevance metrics cover the {config['answerable_questions']} answerable questions"
    )
    for level, label in (
        ("source", "Source-level (right file)"),
        ("chunk", "Chunk-level (right section)"),
    ):
        lines.append(f"{label} metrics")
        lines.append(f"  Hit Rate@1:  {metrics[f'{level}_hit_rate_at_1']:.3f}")
        lines.append(f"  Hit Rate@5:  {metrics[f'{level}_hit_rate_at_5']:.3f}")
        lines.append(f"  Recall@5:    {metrics[f'{level}_recall_at_5']:.3f}")
        lines.append(f"  Precision@5: {metrics[f'{level}_precision_at_5']:.3f}")
        lines.append(f"  MRR:         {metrics[f'{level}_mrr']:.3f}")

    lines.append("Ranking metrics")
    lines.append(f"  nDCG@5:      {metrics['ndcg_at_5']:.3f}")

    lines.append("Diversity metrics")
    lines.append(f"  Avg unique sources@5:   {metrics['avg_unique_sources_at_5']:.3f}")
    lines.append(
        f"  Avg max source concentration@5: {metrics['avg_max_source_concentration_at_5']:.3f}"
    )

    lines.append("Empty retrieval (no chunk above the minimum score)")
    lines.append(
        f"  Answerable questions (lower is better):    "
        f"{metrics['answerable_empty_retrieval_rate']:.3f}"
    )
    lines.append(
        f"  Unanswerable questions (higher is better): "
        f"{metrics['unanswerable_empty_retrieval_rate']:.3f}"
    )

    if "error_analysis" in report:
        lines.append("")
        lines.extend(format_error_analysis_section(report["error_analysis"]))

    lines.append("")
    lines.append("Threshold results")
    for item in report["threshold_results"]:
        status = "PASS" if item["passed"] else "FAIL"
        lines.append(
            f"  {item['name']}: {item['value']:.3f} (threshold {item['threshold']:.3f}) {status}"
        )

    lines.append(f"Overall: {'PASS' if report['overall_pass'] else 'FAIL'}")
    return "\n".join(lines)
