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
        ("source_hit_rate_at_1", settings.eval_source_hit_at_1_threshold),
        ("source_hit_rate_at_5", settings.eval_source_hit_at_5_threshold),
        ("source_mrr", settings.eval_source_mrr_threshold),
        ("chunk_hit_rate_at_5", settings.eval_chunk_hit_at_5_threshold),
    ]
    results = [
        ThresholdResult(
            name=name,
            value=metrics.get(name, 0.0),
            threshold=threshold,
            passed=metrics.get(name, 0.0) >= threshold,
        )
        for name, threshold in min_checks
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
