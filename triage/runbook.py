"""Generate structured runbooks from incident triage results."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class StepStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    SKIPPED = "skipped"


@dataclass
class RunbookStep:
    action: str
    owner: str = "oncall"
    estimated_minutes: int = 5
    status: StepStatus = StepStatus.PENDING
    commands: list[str] = field(default_factory=list)


@dataclass
class Runbook:
    title: str
    severity: str
    steps: list[RunbookStep] = field(default_factory=list)

    def add_step(self, action: str, **kwargs) -> RunbookStep:
        step = RunbookStep(action=action, **kwargs)
        self.steps.append(step)
        return step

    def estimated_time(self) -> int:
        return sum(s.estimated_minutes for s in self.steps if s.status != StepStatus.SKIPPED)

    def progress(self) -> dict:
        total = len(self.steps)
        done = sum(1 for s in self.steps if s.status == StepStatus.DONE)
        return {"total": total, "done": done, "pct": round(done / total * 100) if total else 0}

    def to_markdown(self) -> str:
        lines = [f"# {self.title}", f"**Severity:** {self.severity}", f"**ETA:** ~{self.estimated_time()} min", ""]
        for i, step in enumerate(self.steps, 1):
            check = "x" if step.status == StepStatus.DONE else " "
            lines.append(f"- [{check}] **Step {i}:** {step.action} (owner: {step.owner}, ~{step.estimated_minutes}m)")
            for cmd in step.commands:
                lines.append(f"  ```\n  {cmd}\n  ```")
        return "\n".join(lines)


RUNBOOK_TEMPLATES: dict[str, list[dict]] = {
    "model_latency_spike": [
        {"action": "Check model endpoint health", "commands": ["curl -s $MODEL_URL/health | jq ."], "estimated_minutes": 2},
        {"action": "Check request queue depth", "commands": ["kubectl get hpa -n inference"], "estimated_minutes": 3},
        {"action": "Review recent model deployments", "commands": ["kubectl rollout history deployment/model-server -n inference"], "estimated_minutes": 3},
        {"action": "Scale up replicas if needed", "owner": "infra", "commands": ["kubectl scale deployment/model-server --replicas=4 -n inference"], "estimated_minutes": 5},
        {"action": "Monitor recovery for 10 minutes", "estimated_minutes": 10},
    ],
    "embedding_pipeline_stale": [
        {"action": "Check pipeline scheduler status", "commands": ["airflow dags list-runs -d embedding_pipeline --limit 5"], "estimated_minutes": 2},
        {"action": "Verify source data freshness", "commands": ["psql -c \"SELECT max(updated_at) FROM documents\""], "estimated_minutes": 3},
        {"action": "Trigger manual pipeline run", "commands": ["airflow dags trigger embedding_pipeline"], "estimated_minutes": 2},
        {"action": "Validate new embeddings against baseline", "estimated_minutes": 10},
    ],
    "customer_data_mismatch": [
        {"action": "Identify affected customer(s)", "estimated_minutes": 5},
        {"action": "Compare vector store state vs source", "estimated_minutes": 10},
        {"action": "Re-ingest affected documents", "estimated_minutes": 15},
        {"action": "Notify customer success team", "owner": "cs-lead", "estimated_minutes": 5},
    ],
    "cost_runaway": [
        {"action": "Check token usage by customer", "commands": ["python -m monitor.cost_report --last 24h"], "estimated_minutes": 3},
        {"action": "Identify top-spending queries", "estimated_minutes": 5},
        {"action": "Enable rate limiting if not active", "owner": "infra", "estimated_minutes": 5},
        {"action": "Review and adjust token budgets", "estimated_minutes": 10},
    ],
}


def generate_runbook(playbook_name: str, severity: str) -> Runbook:
    template = RUNBOOK_TEMPLATES.get(playbook_name, [])
    title = playbook_name.replace("_", " ").title()
    runbook = Runbook(title=f"Runbook: {title}", severity=severity)
    for step_def in template:
        runbook.add_step(**step_def)
    return runbook
