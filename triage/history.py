"""Triage history — track incidents over time and detect recurring patterns."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from triage.auto_triage import Severity, TriageResult


@dataclass
class RecurringPattern:
    category: str
    count: int
    severity_distribution: dict[str, int]
    affected_customers: set[str]
    first_seen: str
    last_seen: str


class TriageHistory:
    def __init__(self, max_size: int = 1000):
        self._results: list[TriageResult] = []
        self._max_size = max_size

    def record(self, result: TriageResult) -> None:
        self._results.append(result)
        if len(self._results) > self._max_size:
            self._results = self._results[-self._max_size:]

    @property
    def size(self) -> int:
        return len(self._results)

    def recent(self, n: int = 10) -> list[TriageResult]:
        return list(reversed(self._results[-n:]))

    def by_severity(self, severity: Severity) -> list[TriageResult]:
        return [r for r in self._results if r.severity == severity]

    def by_category(self, category: str) -> list[TriageResult]:
        return [r for r in self._results if r.category == category]

    def detect_recurring_patterns(self, min_occurrences: int = 3) -> list[RecurringPattern]:
        category_groups: dict[str, list[TriageResult]] = defaultdict(list)
        for result in self._results:
            category_groups[result.category].append(result)

        patterns = []
        for category, results in category_groups.items():
            if len(results) < min_occurrences:
                continue

            severity_dist: dict[str, int] = defaultdict(int)
            all_customers: set[str] = set()
            for r in results:
                severity_dist[r.severity.value] += 1
                all_customers.update(r.affected_customers)

            patterns.append(RecurringPattern(
                category=category,
                count=len(results),
                severity_distribution=dict(severity_dist),
                affected_customers=all_customers,
                first_seen=results[0].triaged_at,
                last_seen=results[-1].triaged_at,
            ))

        patterns.sort(key=lambda p: p.count, reverse=True)
        return patterns

    def stats(self) -> dict[str, Any]:
        if not self._results:
            return {"total": 0}

        severity_counts: dict[str, int] = defaultdict(int)
        category_counts: dict[str, int] = defaultdict(int)
        paged_count = 0

        for r in self._results:
            severity_counts[r.severity.value] += 1
            category_counts[r.category] += 1
            if r.should_page:
                paged_count += 1

        return {
            "total": len(self._results),
            "by_severity": dict(severity_counts),
            "by_category": dict(category_counts),
            "paged": paged_count,
            "page_rate": round(paged_count / len(self._results), 3),
        }
