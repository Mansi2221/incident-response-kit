"""Data pipeline health — vector store freshness, ingestion lag, dead letter queues."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any


@dataclass
class PipelineStatus:
    name: str
    status: str  # healthy | degraded | stale | down
    last_successful_run: str | None
    lag_minutes: float
    record_count: int
    error_count: int
    details: str

    @property
    def is_healthy(self) -> bool:
        return self.status == "healthy"


@dataclass
class PipelineHealthReport:
    customer_id: str
    checked_at: str
    pipelines: list[PipelineStatus]
    overall_status: str
    stale_pipelines: list[str]
    recommendations: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "customer_id": self.customer_id,
            "checked_at": self.checked_at,
            "overall_status": self.overall_status,
            "pipelines": [
                {
                    "name": p.name,
                    "status": p.status,
                    "lag_minutes": round(p.lag_minutes, 1),
                    "details": p.details,
                }
                for p in self.pipelines
            ],
            "stale_pipelines": self.stale_pipelines,
            "recommendations": self.recommendations,
        }


def check_vector_store_freshness(
    last_indexed_at: str | None,
    max_staleness_minutes: float = 60.0,
    document_count: int = 0,
) -> PipelineStatus:
    now = datetime.now(timezone.utc)

    if not last_indexed_at:
        return PipelineStatus(
            name="vector_store",
            status="down",
            last_successful_run=None,
            lag_minutes=float("inf"),
            record_count=document_count,
            error_count=0,
            details="No indexing timestamp found — store may be uninitialized",
        )

    try:
        last_run = datetime.fromisoformat(last_indexed_at.replace("Z", "+00:00"))
    except ValueError:
        return PipelineStatus(
            name="vector_store",
            status="down",
            last_successful_run=last_indexed_at,
            lag_minutes=float("inf"),
            record_count=document_count,
            error_count=0,
            details=f"Cannot parse timestamp: {last_indexed_at}",
        )

    lag = (now - last_run).total_seconds() / 60.0

    if lag <= max_staleness_minutes:
        status = "healthy"
        details = f"Last indexed {lag:.0f}min ago ({document_count} documents)"
    elif lag <= max_staleness_minutes * 3:
        status = "degraded"
        details = f"Indexing delayed — {lag:.0f}min since last run (threshold: {max_staleness_minutes:.0f}min)"
    else:
        status = "stale"
        details = f"Vector store stale — {lag:.0f}min since last indexing"

    return PipelineStatus(
        name="vector_store",
        status=status,
        last_successful_run=last_indexed_at,
        lag_minutes=lag,
        record_count=document_count,
        error_count=0,
        details=details,
    )


def check_ingestion_pipeline(
    last_run_at: str | None,
    records_processed: int = 0,
    errors: int = 0,
    max_lag_minutes: float = 30.0,
) -> PipelineStatus:
    now = datetime.now(timezone.utc)

    if not last_run_at:
        return PipelineStatus(
            name="ingestion",
            status="down",
            last_successful_run=None,
            lag_minutes=float("inf"),
            record_count=0,
            error_count=errors,
            details="Ingestion pipeline has never run",
        )

    try:
        last_run = datetime.fromisoformat(last_run_at.replace("Z", "+00:00"))
    except ValueError:
        last_run = now

    lag = (now - last_run).total_seconds() / 60.0
    error_rate = errors / records_processed if records_processed > 0 else 0.0

    if lag <= max_lag_minutes and error_rate < 0.01:
        status = "healthy"
    elif lag <= max_lag_minutes * 2 or error_rate < 0.05:
        status = "degraded"
    else:
        status = "stale"

    return PipelineStatus(
        name="ingestion",
        status=status,
        last_successful_run=last_run_at,
        lag_minutes=lag,
        record_count=records_processed,
        error_count=errors,
        details=f"Processed {records_processed} records, {errors} errors ({error_rate:.1%} error rate), {lag:.0f}min lag",
    )


def check_dead_letter_queue(
    queue_depth: int = 0,
    oldest_message_age_minutes: float = 0.0,
    alert_threshold: int = 100,
) -> PipelineStatus:
    if queue_depth == 0:
        status = "healthy"
        details = "Dead letter queue is empty"
    elif queue_depth < alert_threshold:
        status = "degraded"
        details = f"{queue_depth} messages in DLQ (oldest: {oldest_message_age_minutes:.0f}min)"
    else:
        status = "stale"
        details = f"{queue_depth} messages in DLQ — manual intervention required"

    return PipelineStatus(
        name="dead_letter_queue",
        status=status,
        last_successful_run=None,
        lag_minutes=oldest_message_age_minutes,
        record_count=queue_depth,
        error_count=queue_depth,
        details=details,
    )


def run_pipeline_check(
    customer_id: str,
    vector_store_last_indexed: str | None = None,
    vector_store_doc_count: int = 0,
    ingestion_last_run: str | None = None,
    ingestion_records: int = 0,
    ingestion_errors: int = 0,
    dlq_depth: int = 0,
    dlq_oldest_minutes: float = 0.0,
) -> PipelineHealthReport:
    pipelines = [
        check_vector_store_freshness(vector_store_last_indexed, document_count=vector_store_doc_count),
        check_ingestion_pipeline(ingestion_last_run, ingestion_records, ingestion_errors),
        check_dead_letter_queue(dlq_depth, dlq_oldest_minutes),
    ]

    stale = [p.name for p in pipelines if p.status in ("stale", "down")]
    degraded = [p.name for p in pipelines if p.status == "degraded"]

    if stale:
        overall = "critical"
    elif degraded:
        overall = "degraded"
    else:
        overall = "healthy"

    recommendations: list[str] = []
    for p in pipelines:
        if p.status == "stale" and p.name == "vector_store":
            recommendations.append("Re-run embedding pipeline: irk pipeline-reindex --customer " + customer_id)
        if p.status == "stale" and p.name == "dead_letter_queue":
            recommendations.append("Drain and inspect DLQ messages for root cause")
        if p.status == "down":
            recommendations.append(f"Pipeline '{p.name}' is down — check infrastructure")

    return PipelineHealthReport(
        customer_id=customer_id,
        checked_at=datetime.now(timezone.utc).isoformat(),
        pipelines=pipelines,
        overall_status=overall,
        stale_pipelines=stale,
        recommendations=recommendations,
    )
