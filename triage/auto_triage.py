"""Automated incident triage — classify severity, identify customers, suggest runbooks."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class Severity(str, Enum):
    P0 = "P0"  # Total outage, all customers affected
    P1 = "P1"  # Major degradation, multiple customers affected
    P2 = "P2"  # Partial degradation, single customer or non-critical path
    P3 = "P3"  # Minor issue, no customer impact yet


PLAYBOOK_MAP: dict[str, str] = {
    "latency_spike": "model_latency_spike",
    "high_error_rate": "model_latency_spike",
    "model_drift": "model_latency_spike",
    "stale_embeddings": "embedding_pipeline_stale",
    "pipeline_lag": "embedding_pipeline_stale",
    "data_mismatch": "customer_data_mismatch",
    "wrong_results": "customer_data_mismatch",
    "cost_spike": "cost_runaway",
    "token_budget_exceeded": "cost_runaway",
}


@dataclass
class TriageResult:
    alert_id: str
    severity: Severity
    category: str
    affected_customers: list[str]
    suggested_playbook: str | None
    summary: str
    should_page: bool
    triaged_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "alert_id": self.alert_id,
            "severity": self.severity.value,
            "category": self.category,
            "affected_customers": self.affected_customers,
            "suggested_playbook": self.suggested_playbook,
            "summary": self.summary,
            "should_page": self.should_page,
            "triaged_at": self.triaged_at,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)


def classify_severity(
    error_rate: float,
    latency_p99_ms: float,
    affected_customer_count: int,
    is_total_outage: bool,
) -> Severity:
    if is_total_outage or error_rate > 0.5:
        return Severity.P0
    if error_rate > 0.1 or latency_p99_ms > 10_000 or affected_customer_count > 3:
        return Severity.P1
    if error_rate > 0.01 or latency_p99_ms > 5_000 or affected_customer_count >= 1:
        return Severity.P2
    return Severity.P3


def identify_affected_customers(
    error_logs: list[dict[str, Any]],
) -> list[str]:
    customers: set[str] = set()
    for entry in error_logs:
        customer_id = entry.get("customer_id") or entry.get("tenant_id")
        if customer_id:
            customers.add(str(customer_id))
    return sorted(customers)


def suggest_playbook(category: str) -> str | None:
    return PLAYBOOK_MAP.get(category)


def triage_alert(
    alert_id: str,
    category: str,
    error_rate: float = 0.0,
    latency_p99_ms: float = 0.0,
    affected_customers: list[str] | None = None,
    is_total_outage: bool = False,
) -> TriageResult:
    customers = affected_customers or []
    severity = classify_severity(
        error_rate=error_rate,
        latency_p99_ms=latency_p99_ms,
        affected_customer_count=len(customers),
        is_total_outage=is_total_outage,
    )
    playbook = suggest_playbook(category)
    should_page = severity in (Severity.P0, Severity.P1)

    summary_parts = [f"[{severity.value}] {category}"]
    if customers:
        summary_parts.append(f"affecting {len(customers)} customer(s)")
    if error_rate > 0:
        summary_parts.append(f"error_rate={error_rate:.1%}")
    if latency_p99_ms > 0:
        summary_parts.append(f"p99={latency_p99_ms:.0f}ms")

    return TriageResult(
        alert_id=alert_id,
        severity=severity,
        category=category,
        affected_customers=customers,
        suggested_playbook=playbook,
        summary=" | ".join(summary_parts),
        should_page=should_page,
    )
