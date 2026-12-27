# incident-response-kit

Production debugging toolkit for AI systems — automated triage, log analysis, model drift detection, and incident playbooks.

Built for **Forward Deployed Engineers** who manage customer AI deployments and need to diagnose production issues fast.

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                  Incident Alert                     │
│           (PagerDuty / Slack / Webhook)             │
└───────────────────┬─────────────────────────────────┘
                    │
                    ▼
┌─────────────────────────────────────────────────────┐
│               Auto-Triage Engine                    │
│  ┌────────────┐ ┌──────────────┐ ┌──────────────┐  │
│  │ Log        │ │ Model Drift  │ │ Pipeline     │  │
│  │ Analyzer   │ │ Detector     │ │ Health Check │  │
│  └─────┬──────┘ └──────┬───────┘ └──────┬───────┘  │
│        └───────────┬───┘───────────┬─────┘          │
│                    ▼               ▼                │
│          ┌─────────────────────────────┐            │
│          │  Severity Classification    │            │
│          │  P0 │ P1 │ P2 │ P3         │            │
│          └─────────────┬───────────────┘            │
│                        ▼                            │
│          ┌─────────────────────────────┐            │
│          │  Playbook Recommendation    │            │
│          │  + Affected Customer List   │            │
│          └─────────────────────────────┘            │
└─────────────────────────────────────────────────────┘
```

## When to Use

| Situation | Tool |
|-----------|------|
| Alert fires, need fast triage | `irk triage --alert <id>` |
| Latency spike on model endpoint | `irk analyze-logs --service inference` |
| Customer reports stale results | `irk pipeline-check --customer <id>` |
| Suspect model drift | `irk drift-check --model <name>` |
| Need incident playbook | `irk playbook <name>` |

## Quick Start

```bash
pip install -e .

# Auto-triage an incident
irk triage --alert ALR-2024-0891

# Analyze logs for anomalies in the last hour
irk analyze-logs --service inference --window 1h

# Check model drift against baseline
irk drift-check --model customer-rag-v2 --baseline 2024-12-01

# Check data pipeline freshness
irk pipeline-check --customer acme-corp

# Open a playbook
irk playbook model-latency-spike
```

## Playbooks

| Playbook | When to Use |
|----------|-------------|
| [Model Latency Spike](playbooks/model_latency_spike.md) | p95 latency > 2x baseline |
| [Embedding Pipeline Stale](playbooks/embedding_pipeline_stale.md) | Vector store not refreshing |
| [Customer Data Mismatch](playbooks/customer_data_mismatch.md) | Customer sees wrong/old results |
| [Cost Runaway](playbooks/cost_runaway.md) | Unexpected LLM API cost spike |

## Monitoring

Import `dashboards/grafana_ai_ops.json` into Grafana for real-time AI operations monitoring.

Tracks: inference latency, error rates, model drift scores, pipeline freshness, token usage, and cost per customer.

## Project Structure

```
incident-response-kit/
├── triage/
│   ├── auto_triage.py        # Severity classification + runbook matching
│   ├── log_analyzer.py       # Structured log anomaly detection
│   ├── model_drift.py        # Statistical drift detection
│   └── data_pipeline_check.py # Pipeline freshness + health
├── playbooks/                 # Step-by-step incident playbooks
├── dashboards/                # Grafana dashboard configs
├── tests/                     # Test suite
└── .github/workflows/         # CI pipeline
```

## License

MIT
