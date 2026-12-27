"""Tests for auto-triage, log analysis, model drift, and pipeline checks."""

import pytest

from triage.auto_triage import (
    Severity,
    classify_severity,
    identify_affected_customers,
    suggest_playbook,
    triage_alert,
)
from triage.data_pipeline_check import (
    check_dead_letter_queue,
    check_ingestion_pipeline,
    check_vector_store_freshness,
)
from triage.log_analyzer import (
    detect_error_rate_spike,
    detect_oom_kills,
    get_top_errors,
)


class TestSeverityClassification:
    def test_total_outage_is_p0(self):
        assert classify_severity(0.0, 0.0, 0, is_total_outage=True) == Severity.P0

    def test_high_error_rate_is_p0(self):
        assert classify_severity(0.6, 0.0, 0, is_total_outage=False) == Severity.P0

    def test_moderate_error_rate_is_p1(self):
        assert classify_severity(0.15, 0.0, 0, is_total_outage=False) == Severity.P1

    def test_high_latency_is_p1(self):
        assert classify_severity(0.0, 15_000, 0, is_total_outage=False) == Severity.P1

    def test_many_customers_affected_is_p1(self):
        assert classify_severity(0.0, 0.0, 5, is_total_outage=False) == Severity.P1

    def test_single_customer_is_p2(self):
        assert classify_severity(0.005, 1000, 1, is_total_outage=False) == Severity.P2

    def test_no_issues_is_p3(self):
        assert classify_severity(0.0, 100, 0, is_total_outage=False) == Severity.P3


class TestAffectedCustomers:
    def test_extracts_customer_ids(self):
        logs = [
            {"customer_id": "acme"},
            {"customer_id": "globex"},
            {"customer_id": "acme"},
        ]
        result = identify_affected_customers(logs)
        assert result == ["acme", "globex"]

    def test_handles_tenant_id_field(self):
        logs = [{"tenant_id": "initech"}]
        assert identify_affected_customers(logs) == ["initech"]

    def test_empty_logs(self):
        assert identify_affected_customers([]) == []


class TestPlaybookMapping:
    def test_latency_spike_maps_to_playbook(self):
        assert suggest_playbook("latency_spike") == "model_latency_spike"

    def test_cost_spike_maps_to_playbook(self):
        assert suggest_playbook("cost_spike") == "cost_runaway"

    def test_unknown_category_returns_none(self):
        assert suggest_playbook("unknown_category") is None


class TestTriageAlert:
    def test_p0_alert_should_page(self):
        result = triage_alert("ALR-001", "latency_spike", is_total_outage=True)
        assert result.severity == Severity.P0
        assert result.should_page is True

    def test_p3_alert_should_not_page(self):
        result = triage_alert("ALR-002", "minor_issue")
        assert result.severity == Severity.P3
        assert result.should_page is False

    def test_includes_affected_customers(self):
        result = triage_alert("ALR-003", "latency_spike", affected_customers=["acme", "globex"])
        assert result.affected_customers == ["acme", "globex"]


class TestLogAnalyzer:
    def test_error_spike_detected(self):
        entries = [{"level": "error"}] * 20 + [{"level": "info"}] * 80
        result = detect_error_rate_spike(entries, baseline_error_rate=0.01)
        assert result is not None
        assert result.kind == "error_rate_spike"

    def test_no_spike_at_baseline(self):
        entries = [{"level": "error"}] + [{"level": "info"}] * 99
        result = detect_error_rate_spike(entries, baseline_error_rate=0.01)
        assert result is None

    def test_oom_kills_detected(self):
        entries = [{"message": "Container OOMKilled"}, {"message": "normal log"}]
        result = detect_oom_kills(entries)
        assert result is not None
        assert result.kind == "oom_kills"

    def test_no_oom_kills(self):
        entries = [{"message": "all good"}]
        assert detect_oom_kills(entries) is None

    def test_top_errors_ranked(self):
        entries = [
            {"level": "error", "message": "timeout"},
            {"level": "error", "message": "timeout"},
            {"level": "error", "message": "auth failed"},
            {"level": "info", "message": "ok"},
        ]
        top = get_top_errors(entries, limit=2)
        assert top[0] == ("timeout", 2)
        assert top[1] == ("auth failed", 1)


class TestPipelineCheck:
    def test_no_timestamp_is_down(self):
        result = check_vector_store_freshness(None)
        assert result.status == "down"

    def test_empty_dlq_is_healthy(self):
        result = check_dead_letter_queue(queue_depth=0)
        assert result.status == "healthy"

    def test_deep_dlq_is_stale(self):
        result = check_dead_letter_queue(queue_depth=500)
        assert result.status == "stale"

    def test_no_ingestion_run_is_down(self):
        result = check_ingestion_pipeline(None)
        assert result.status == "down"
