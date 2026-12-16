"""Evaluation report building and formatting."""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from app.config import Settings
from app.evaluation.answerability import (
    answerability_accuracy,
    empty_retrieval_rate,
    false_evidence_rate,
)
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
    unique_source_recall_at_k,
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
    answerable = [
        (question, results)
        for question, results in zip(questions, results_per_question, strict=True)
        if question.answerable
    ]
    answerable_questions = [question for question, _ in answerable]
    answerable_results = [results for _, results in answerable]

    return {
        "hit_rate_at_1": hit_rate_at_k(questions, results_per_question, 1, chunk_level=True),
        "hit_rate_at_5": hit_rate_at_k(questions, results_per_question, k, chunk_level=False),
        "chunk_hit_rate_at_5": hit_rate_at_k(questions, results_per_question, k, chunk_level=True),
        "answerable_chunk_hit_rate_at_5": hit_rate_at_k(
            answerable_questions, answerable_results, k, chunk_level=True
        ),
        "recall_at_5": recall_at_k(questions, results_per_question, k, chunk_level=False),
        "chunk_recall_at_5": recall_at_k(questions, results_per_question, k, chunk_level=True),
        "precision_at_5": precision_at_k(questions, results_per_question, k, chunk_level=False),
        "chunk_precision_at_5": precision_at_k(
            questions, results_per_question, k, chunk_level=True
        ),
        "mrr": mean_reciprocal_rank(questions, results_per_question, chunk_level=False),
        "chunk_mrr": mean_reciprocal_rank(questions, results_per_question, chunk_level=True),
        "ndcg_at_5": ndcg_at_k(questions, results_per_question, k),
        "unique_source_recall_at_5": unique_source_recall_at_k(questions, results_per_question, k),
        "avg_unique_sources_at_5": average_unique_sources(results_per_question, k),
        "avg_max_source_concentration_at_5": average_max_source_concentration(
            results_per_question, k
        ),
        "answerability_accuracy": answerability_accuracy(questions, results_per_question),
        "false_evidence_rate": false_evidence_rate(questions, results_per_question),
        "empty_retrieval_rate": empty_retrieval_rate(results_per_question),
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
            "thresholds": {
                "hit_rate_at_1": settings.eval_hit_rate_at_1_threshold,
                "hit_rate_at_5": settings.eval_hit_rate_at_5_threshold,
                "recall_at_5": settings.eval_recall_at_5_threshold,
                "mrr": settings.eval_mrr_threshold,
            },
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
    lines.append("Source-level metrics")
    lines.append(f"  Hit Rate@1:  {metrics['hit_rate_at_1']:.3f}")
    lines.append(f"  Hit Rate@5:  {metrics['hit_rate_at_5']:.3f}")
    lines.append(f"  Recall@5:    {metrics['recall_at_5']:.3f}")
    lines.append(f"  Precision@5: {metrics['precision_at_5']:.3f}")
    lines.append(f"  MRR:         {metrics['mrr']:.3f}")

    lines.append("Chunk-level metrics")
    lines.append(f"  Hit Rate@5:  {metrics['chunk_hit_rate_at_5']:.3f}")
    lines.append(f"  Answerable Hit Rate@5: {metrics['answerable_chunk_hit_rate_at_5']:.3f}")
    lines.append(f"  Recall@5:    {metrics['chunk_recall_at_5']:.3f}")
    lines.append(f"  Precision@5: {metrics['chunk_precision_at_5']:.3f}")
    lines.append(f"  MRR:         {metrics['chunk_mrr']:.3f}")

    lines.append("Ranking metrics")
    lines.append(f"  nDCG@5:      {metrics['ndcg_at_5']:.3f}")

    lines.append("Diversity metrics")
    lines.append(f"  Unique-source Recall@5: {metrics['unique_source_recall_at_5']:.3f}")
    lines.append(f"  Avg unique sources@5:   {metrics['avg_unique_sources_at_5']:.3f}")
    lines.append(
        f"  Avg max source concentration@5: {metrics['avg_max_source_concentration_at_5']:.3f}"
    )

    lines.append("Answerability metrics")
    lines.append(f"  Answerability accuracy: {metrics['answerability_accuracy']:.3f}")
    lines.append(f"  False evidence rate:    {metrics['false_evidence_rate']:.3f}")
    lines.append(f"  Empty retrieval rate:   {metrics['empty_retrieval_rate']:.3f}")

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
