"""Tests for model drift detection module."""

import numpy as np
import pytest

from triage.model_drift import (
    compute_js_divergence,
    compute_psi,
    detect_confidence_drift,
    detect_latency_drift,
    detect_output_length_drift,
    run_drift_check,
)


class TestComputePSI:
    def test_identical_distributions_returns_near_zero(self):
        data = np.random.normal(0.5, 0.1, 1000)
        psi = compute_psi(data, data)
        assert psi < 0.01

    def test_shifted_distribution_returns_high_psi(self):
        baseline = np.random.normal(0.5, 0.1, 1000)
        shifted = np.random.normal(0.8, 0.1, 1000)
        psi = compute_psi(baseline, shifted)
        assert psi > 0.2

    def test_psi_is_non_negative(self):
        a = np.random.uniform(0, 1, 500)
        b = np.random.uniform(0, 1, 500)
        assert compute_psi(a, b) >= 0


class TestComputeJSDivergence:
    def test_identical_distributions_near_zero(self):
        data = np.random.normal(50, 10, 1000)
        js = compute_js_divergence(data, data)
        assert js < 0.01

    def test_different_distributions_positive(self):
        a = np.random.normal(50, 10, 1000)
        b = np.random.normal(80, 10, 1000)
        js = compute_js_divergence(a, b)
        assert js > 0.1

    def test_js_divergence_is_symmetric(self):
        a = np.random.normal(0, 1, 500)
        b = np.random.normal(2, 1, 500)
        js_ab = compute_js_divergence(a, b)
        js_ba = compute_js_divergence(b, a)
        assert abs(js_ab - js_ba) < 0.05


class TestDetectConfidenceDrift:
    def test_no_drift_when_distributions_match(self):
        np.random.seed(42)
        baseline = np.random.normal(0.85, 0.05, 500)
        current = np.random.normal(0.85, 0.05, 500)
        result = detect_confidence_drift(baseline, current)
        assert not result.is_drifted
        assert result.name == "confidence_distribution"

    def test_drift_detected_when_distribution_shifts(self):
        np.random.seed(42)
        baseline = np.random.normal(0.9, 0.03, 500)
        current = np.random.normal(0.5, 0.15, 500)
        result = detect_confidence_drift(baseline, current)
        assert result.is_drifted
        assert result.statistic > 0.2


class TestDetectLatencyDrift:
    def test_no_drift_at_similar_latencies(self):
        baseline = np.array([100, 110, 105, 95, 102])
        current = np.array([103, 108, 112, 97, 101])
        result = detect_latency_drift(baseline, current)
        assert not result.is_drifted

    def test_drift_when_latency_doubles(self):
        baseline = np.array([100, 110, 105, 95, 102])
        current = np.array([250, 280, 260, 300, 270])
        result = detect_latency_drift(baseline, current)
        assert result.is_drifted
        assert result.statistic >= 2.0


class TestDetectOutputLengthDrift:
    def test_no_drift_with_similar_lengths(self):
        np.random.seed(42)
        baseline = np.random.normal(500, 50, 300).astype(int)
        current = np.random.normal(500, 50, 300).astype(int)
        result = detect_output_length_drift(baseline, current)
        assert not result.is_drifted

    def test_drift_with_different_lengths(self):
        np.random.seed(42)
        baseline = np.random.normal(500, 50, 300).astype(int)
        current = np.random.normal(1500, 200, 300).astype(int)
        result = detect_output_length_drift(baseline, current)
        assert result.is_drifted


class TestRunDriftCheck:
    def test_full_drift_check_no_drift(self):
        np.random.seed(42)
        report = run_drift_check(
            model_name="gpt-4",
            baseline_date="2024-01-01",
            baseline_confidences=np.random.normal(0.9, 0.03, 200).tolist(),
            current_confidences=np.random.normal(0.9, 0.03, 200).tolist(),
        )
        assert report.model_name == "gpt-4"
        assert not report.overall_drifted
        assert len(report.metrics) == 1
        assert report.recommendation == "No significant drift. Continue monitoring."

    def test_full_drift_check_with_all_metrics(self):
        np.random.seed(42)
        report = run_drift_check(
            model_name="claude-3",
            baseline_date="2024-06-01",
            baseline_confidences=np.random.normal(0.9, 0.03, 200).tolist(),
            current_confidences=np.random.normal(0.5, 0.15, 200).tolist(),
            baseline_latencies=[100, 110, 105, 95] * 50,
            current_latencies=[250, 280, 260, 300] * 50,
            baseline_output_lengths=[500, 520, 480, 510] * 50,
            current_output_lengths=[1500, 1600, 1400, 1550] * 50,
        )
        assert report.overall_drifted
        assert len(report.metrics) == 3
        assert "Drift detected" in report.recommendation

    def test_drift_report_to_dict(self):
        np.random.seed(42)
        report = run_drift_check(
            model_name="test-model",
            baseline_date="2024-01-01",
            baseline_confidences=[0.9] * 100,
            current_confidences=[0.9] * 100,
        )
        d = report.to_dict()
        assert d["model_name"] == "test-model"
        assert "metrics" in d
        assert "drift_score" in d
