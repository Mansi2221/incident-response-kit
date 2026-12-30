"""Escalation chain — route incidents to the right people based on severity and category."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from triage.auto_triage import Severity


@dataclass
class EscalationContact:
    name: str
    role: str
    channel: str
    notify_via: list[str] = field(default_factory=lambda: ["slack"])


@dataclass
class EscalationPolicy:
    severity: Severity
    contacts: list[EscalationContact]
    response_time_minutes: int
    auto_page: bool = False


DEFAULT_POLICIES: dict[str, EscalationPolicy] = {
    Severity.P0.value: EscalationPolicy(
        severity=Severity.P0,
        contacts=[
            EscalationContact("On-Call Engineer", "primary", "#incident-war-room", ["slack", "pagerduty"]),
            EscalationContact("Engineering Manager", "secondary", "#incident-war-room", ["slack", "phone"]),
            EscalationContact("VP Engineering", "executive", "#exec-alerts", ["slack", "email"]),
        ],
        response_time_minutes=5,
        auto_page=True,
    ),
    Severity.P1.value: EscalationPolicy(
        severity=Severity.P1,
        contacts=[
            EscalationContact("On-Call Engineer", "primary", "#incidents", ["slack", "pagerduty"]),
            EscalationContact("Team Lead", "secondary", "#incidents", ["slack"]),
        ],
        response_time_minutes=15,
        auto_page=True,
    ),
    Severity.P2.value: EscalationPolicy(
        severity=Severity.P2,
        contacts=[
            EscalationContact("On-Call Engineer", "primary", "#alerts", ["slack"]),
        ],
        response_time_minutes=60,
        auto_page=False,
    ),
    Severity.P3.value: EscalationPolicy(
        severity=Severity.P3,
        contacts=[
            EscalationContact("On-Call Engineer", "primary", "#alerts", ["slack"]),
        ],
        response_time_minutes=240,
        auto_page=False,
    ),
}

CATEGORY_OVERRIDES: dict[str, list[EscalationContact]] = {
    "cost_spike": [
        EscalationContact("FinOps Lead", "domain", "#cost-alerts", ["slack", "email"]),
    ],
    "model_drift": [
        EscalationContact("ML Engineer", "domain", "#ml-alerts", ["slack"]),
    ],
    "data_mismatch": [
        EscalationContact("Data Engineer", "domain", "#data-pipeline", ["slack"]),
    ],
}


def get_escalation_policy(severity: Severity) -> EscalationPolicy:
    return DEFAULT_POLICIES[severity.value]


def get_escalation_contacts(
    severity: Severity,
    category: str,
) -> list[EscalationContact]:
    policy = get_escalation_policy(severity)
    contacts = list(policy.contacts)

    domain_contacts = CATEGORY_OVERRIDES.get(category, [])
    contacts.extend(domain_contacts)

    return contacts


def build_notification_plan(
    severity: Severity,
    category: str,
    alert_id: str,
) -> dict[str, Any]:
    policy = get_escalation_policy(severity)
    contacts = get_escalation_contacts(severity, category)

    channels: dict[str, list[str]] = {}
    for contact in contacts:
        for method in contact.notify_via:
            channels.setdefault(method, []).append(f"{contact.name} ({contact.role})")

    return {
        "alert_id": alert_id,
        "severity": severity.value,
        "category": category,
        "response_time_minutes": policy.response_time_minutes,
        "auto_page": policy.auto_page,
        "notifications": channels,
        "total_contacts": len(contacts),
    }
