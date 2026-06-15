"""Threshold configuration and pass/fail evaluation."""

from dataclasses import dataclass

from app.config import Settings


@dataclass(frozen=True)
class ThresholdResult:
    name: str
    value: float
    threshold: float
    passed: bool


@dataclass(frozen=True)
class ThresholdReport:
    results: list[ThresholdResult]

    @property
    def passed(self) -> bool:
        return all(result.passed for result in self.results)


def evaluate_thresholds(settings: Settings, metrics: dict[str, float]) -> ThresholdReport:
    min_checks = [
        ("hit_rate_at_1", metrics.get("hit_rate_at_1", 0.0), settings.eval_hit_rate_at_1_threshold),
        ("hit_rate_at_5", metrics.get("hit_rate_at_5", 0.0), settings.eval_hit_rate_at_5_threshold),
        ("recall_at_5", metrics.get("recall_at_5", 0.0), settings.eval_recall_at_5_threshold),
        ("mrr", metrics.get("mrr", 0.0), settings.eval_mrr_threshold),
        (
            "answerable_chunk_hit_rate_at_5",
            metrics.get("answerable_chunk_hit_rate_at_5", 0.0),
            settings.eval_answerable_chunk_hit_at_5_threshold,
        ),
    ]
    results = [
        ThresholdResult(name=name, value=value, threshold=threshold, passed=value >= threshold)
        for name, value, threshold in min_checks
    ]

    # Max-based gate: stale legacy chunks must not appear in retrieval failures.
    stale = metrics.get("stale_chunk_failures", 0.0)
    results.append(
        ThresholdResult(
            name="stale_chunk_failures",
            value=stale,
            threshold=settings.eval_max_stale_chunk_failures,
            passed=stale <= settings.eval_max_stale_chunk_failures,
        )
    )
    return ThresholdReport(results=results)
