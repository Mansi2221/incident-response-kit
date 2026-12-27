"""Model drift detection — compare inference distributions against baselines."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import numpy as np


@dataclass
class DriftMetric:
    name: str
    statistic: float
    p_value: float
    is_drifted: bool
    threshold: float
    details: str


@dataclass
class DriftReport:
    model_name: str
    baseline_date: str
    evaluation_date: str
    sample_size_baseline: int
    sample_size_current: int
    metrics: list[DriftMetric]
    overall_drifted: bool
    drift_score: float
    recommendation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_name": self.model_name,
            "baseline_date": self.baseline_date,
            "evaluation_date": self.evaluation_date,
            "sample_sizes": {
                "baseline": self.sample_size_baseline,
                "current": self.sample_size_current,
            },
            "metrics": [
                {
                    "name": m.name,
                    "statistic": round(m.statistic, 4),
                    "p_value": round(m.p_value, 6),
                    "is_drifted": m.is_drifted,
                }
                for m in self.metrics
            ],
            "overall_drifted": self.overall_drifted,
            "drift_score": round(self.drift_score, 4),
            "recommendation": self.recommendation,
        }


def compute_psi(
    baseline: np.ndarray, current: np.ndarray, bins: int = 10
) -> float:
    """Population Stability Index — measures distribution shift."""
    breakpoints = np.linspace(
        min(baseline.min(), current.min()),
        max(baseline.max(), current.max()),
        bins + 1,
    )
    baseline_counts = np.histogram(baseline, bins=breakpoints)[0] + 1
    current_counts = np.histogram(current, bins=breakpoints)[0] + 1

    baseline_pct = baseline_counts / baseline_counts.sum()
    current_pct = current_counts / current_counts.sum()

    psi = np.sum((current_pct - baseline_pct) * np.log(current_pct / baseline_pct))
    return float(psi)


def compute_js_divergence(
    baseline: np.ndarray, current: np.ndarray, bins: int = 50
) -> float:
    """Jensen-Shannon divergence — symmetric KL divergence."""
    breakpoints = np.linspace(
        min(baseline.min(), current.min()),
        max(baseline.max(), current.max()),
        bins + 1,
    )
    p = np.histogram(baseline, bins=breakpoints)[0].astype(float) + 1e-10
    q = np.histogram(current, bins=breakpoints)[0].astype(float) + 1e-10
    p /= p.sum()
    q /= q.sum()
    m = 0.5 * (p + q)

    kl_pm = float(np.sum(p * np.log(p / m)))
    kl_qm = float(np.sum(q * np.log(q / m)))
    return 0.5 * (kl_pm + kl_qm)


def detect_confidence_drift(
    baseline_scores: np.ndarray,
    current_scores: np.ndarray,
    psi_threshold: float = 0.2,
) -> DriftMetric:
    psi = compute_psi(baseline_scores, current_scores)
    is_drifted = psi > psi_threshold

    if psi < 0.1:
        details = "No significant drift in confidence distribution"
    elif psi < 0.2:
        details = "Minor drift detected — monitor closely"
    else:
        details = f"Significant drift (PSI={psi:.3f}) — investigate model inputs"

    return DriftMetric(
        name="confidence_distribution",
        statistic=psi,
        p_value=0.0,
        is_drifted=is_drifted,
        threshold=psi_threshold,
        details=details,
    )


def detect_latency_drift(
    baseline_latencies: np.ndarray,
    current_latencies: np.ndarray,
    threshold_factor: float = 2.0,
) -> DriftMetric:
    baseline_p50 = float(np.median(baseline_latencies))
    current_p50 = float(np.median(current_latencies))
    factor = current_p50 / baseline_p50 if baseline_p50 > 0 else 0.0
    is_drifted = factor >= threshold_factor

    return DriftMetric(
        name="inference_latency",
        statistic=factor,
        p_value=0.0,
        is_drifted=is_drifted,
        threshold=threshold_factor,
        details=f"Median latency {current_p50:.0f}ms vs baseline {baseline_p50:.0f}ms ({factor:.1f}x)",
    )


def detect_output_length_drift(
    baseline_lengths: np.ndarray,
    current_lengths: np.ndarray,
    js_threshold: float = 0.1,
) -> DriftMetric:
    js_div = compute_js_divergence(baseline_lengths, current_lengths)
    is_drifted = js_div > js_threshold

    return DriftMetric(
        name="output_token_length",
        statistic=js_div,
        p_value=0.0,
        is_drifted=is_drifted,
        threshold=js_threshold,
        details=f"JS divergence={js_div:.4f} (threshold={js_threshold})",
    )


def run_drift_check(
    model_name: str,
    baseline_date: str,
    baseline_confidences: list[float],
    current_confidences: list[float],
    baseline_latencies: list[float] | None = None,
    current_latencies: list[float] | None = None,
    baseline_output_lengths: list[int] | None = None,
    current_output_lengths: list[int] | None = None,
) -> DriftReport:
    metrics: list[DriftMetric] = []

    b_conf = np.array(baseline_confidences)
    c_conf = np.array(current_confidences)
    metrics.append(detect_confidence_drift(b_conf, c_conf))

    if baseline_latencies and current_latencies:
        metrics.append(
            detect_latency_drift(np.array(baseline_latencies), np.array(current_latencies))
        )

    if baseline_output_lengths and current_output_lengths:
        metrics.append(
            detect_output_length_drift(
                np.array(baseline_output_lengths), np.array(current_output_lengths)
            )
        )

    drift_score = sum(m.statistic for m in metrics) / len(metrics) if metrics else 0.0
    overall_drifted = any(m.is_drifted for m in metrics)

    if overall_drifted:
        drifted_names = [m.name for m in metrics if m.is_drifted]
        recommendation = f"Drift detected in: {', '.join(drifted_names)}. Retrain or investigate input distribution changes."
    else:
        recommendation = "No significant drift. Continue monitoring."

    return DriftReport(
        model_name=model_name,
        baseline_date=baseline_date,
        evaluation_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        sample_size_baseline=len(baseline_confidences),
        sample_size_current=len(current_confidences),
        metrics=metrics,
        overall_drifted=overall_drifted,
        drift_score=drift_score,
        recommendation=recommendation,
    )
