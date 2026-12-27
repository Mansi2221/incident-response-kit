"""Structured log anomaly detection — error spikes, latency degradation, OOM kills."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass
class Anomaly:
    kind: str
    severity: str
    metric: str
    current_value: float
    baseline_value: float
    deviation_factor: float
    window_start: str
    window_end: str
    details: str

    @property
    def is_critical(self) -> bool:
        return self.severity in ("critical", "high")


@dataclass
class LogAnalysisReport:
    service: str
    window_minutes: int
    total_entries: int
    error_count: int
    error_rate: float
    anomalies: list[Anomaly]
    top_errors: list[tuple[str, int]]
    recent_deployments: list[dict[str, Any]]

    @property
    def has_critical_anomalies(self) -> bool:
        return any(a.is_critical for a in self.anomalies)


def parse_log_entries(raw_logs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    parsed = []
    for entry in raw_logs:
        ts = entry.get("timestamp") or entry.get("ts") or entry.get("time")
        if isinstance(ts, str):
            try:
                entry["_parsed_time"] = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            except ValueError:
                entry["_parsed_time"] = datetime.now(timezone.utc)
        parsed.append(entry)
    return parsed


def detect_error_rate_spike(
    entries: list[dict[str, Any]],
    baseline_error_rate: float = 0.01,
    spike_threshold: float = 5.0,
) -> Anomaly | None:
    if not entries:
        return None

    error_count = sum(
        1 for e in entries if e.get("level") in ("error", "ERROR", "fatal", "FATAL")
    )
    current_rate = error_count / len(entries)

    if baseline_error_rate > 0 and current_rate / baseline_error_rate >= spike_threshold:
        return Anomaly(
            kind="error_rate_spike",
            severity="critical" if current_rate > 0.1 else "high",
            metric="error_rate",
            current_value=current_rate,
            baseline_value=baseline_error_rate,
            deviation_factor=current_rate / baseline_error_rate,
            window_start=_get_window_bound(entries, "first"),
            window_end=_get_window_bound(entries, "last"),
            details=f"Error rate {current_rate:.1%} is {current_rate / baseline_error_rate:.1f}x baseline ({baseline_error_rate:.1%})",
        )
    return None


def detect_latency_degradation(
    entries: list[dict[str, Any]],
    baseline_p99_ms: float = 500.0,
    degradation_threshold: float = 3.0,
) -> Anomaly | None:
    latencies = [
        e["duration_ms"]
        for e in entries
        if isinstance(e.get("duration_ms"), (int, float))
    ]
    if len(latencies) < 10:
        return None

    latencies.sort()
    p99_index = int(len(latencies) * 0.99)
    current_p99 = latencies[p99_index]

    if baseline_p99_ms > 0 and current_p99 / baseline_p99_ms >= degradation_threshold:
        return Anomaly(
            kind="latency_degradation",
            severity="critical" if current_p99 > 10_000 else "high",
            metric="p99_latency_ms",
            current_value=current_p99,
            baseline_value=baseline_p99_ms,
            deviation_factor=current_p99 / baseline_p99_ms,
            window_start=_get_window_bound(entries, "first"),
            window_end=_get_window_bound(entries, "last"),
            details=f"p99 latency {current_p99:.0f}ms is {current_p99 / baseline_p99_ms:.1f}x baseline ({baseline_p99_ms:.0f}ms)",
        )
    return None


def detect_oom_kills(entries: list[dict[str, Any]]) -> Anomaly | None:
    oom_entries = [
        e for e in entries
        if "OOMKilled" in str(e.get("message", ""))
        or "out of memory" in str(e.get("message", "")).lower()
        or e.get("reason") == "OOMKilled"
    ]
    if not oom_entries:
        return None

    return Anomaly(
        kind="oom_kills",
        severity="critical",
        metric="oom_kill_count",
        current_value=float(len(oom_entries)),
        baseline_value=0.0,
        deviation_factor=float("inf"),
        window_start=_get_window_bound(entries, "first"),
        window_end=_get_window_bound(entries, "last"),
        details=f"{len(oom_entries)} OOM kills detected — check memory limits and batch sizes",
    )


def get_top_errors(
    entries: list[dict[str, Any]], limit: int = 5
) -> list[tuple[str, int]]:
    error_entries = [
        e for e in entries if e.get("level") in ("error", "ERROR", "fatal", "FATAL")
    ]
    counter: Counter[str] = Counter()
    for e in error_entries:
        key = e.get("error_type") or e.get("exception") or e.get("message", "unknown")
        counter[str(key)[:120]] += 1
    return counter.most_common(limit)


def correlate_with_deployments(
    entries: list[dict[str, Any]],
    deployment_log: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not deployment_log:
        return []

    window_start = _get_window_bound(entries, "first")
    recent = []
    for d in deployment_log:
        deployed_at = d.get("deployed_at", "")
        if deployed_at >= window_start:
            recent.append(d)
    return recent


def analyze_logs(
    entries: list[dict[str, Any]],
    service: str = "inference",
    window_minutes: int = 60,
    baseline_error_rate: float = 0.01,
    baseline_p99_ms: float = 500.0,
    deployment_log: list[dict[str, Any]] | None = None,
) -> LogAnalysisReport:
    parsed = parse_log_entries(entries)
    anomalies: list[Anomaly] = []

    error_spike = detect_error_rate_spike(parsed, baseline_error_rate)
    if error_spike:
        anomalies.append(error_spike)

    latency_deg = detect_latency_degradation(parsed, baseline_p99_ms)
    if latency_deg:
        anomalies.append(latency_deg)

    oom = detect_oom_kills(parsed)
    if oom:
        anomalies.append(oom)

    error_count = sum(
        1 for e in parsed if e.get("level") in ("error", "ERROR", "fatal", "FATAL")
    )

    return LogAnalysisReport(
        service=service,
        window_minutes=window_minutes,
        total_entries=len(parsed),
        error_count=error_count,
        error_rate=error_count / len(parsed) if parsed else 0.0,
        anomalies=anomalies,
        top_errors=get_top_errors(parsed),
        recent_deployments=correlate_with_deployments(
            parsed, deployment_log or []
        ),
    )


def _get_window_bound(entries: list[dict[str, Any]], which: str) -> str:
    times = [e["_parsed_time"] for e in entries if "_parsed_time" in e]
    if not times:
        return datetime.now(timezone.utc).isoformat()
    target = min(times) if which == "first" else max(times)
    return target.isoformat()
