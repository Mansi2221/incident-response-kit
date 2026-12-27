# Playbook: Model Latency Spike

**Trigger:** p95 inference latency > 2x baseline for 5+ minutes

## Severity Assessment

| Condition | Severity |
|-----------|----------|
| p99 > 30s, customers timing out | P0 |
| p95 > 5s, degraded experience | P1 |
| p95 > 2x baseline, no timeouts | P2 |

## Diagnosis Steps

### 1. Check if it's model-side or infra-side

```bash
# Compare model inference time vs total request time
irk analyze-logs --service inference --window 30m --metric breakdown

# If model_time ≈ total_time → model issue
# If model_time << total_time → network/infra issue
```

### 2. Check recent deployments

```bash
irk analyze-logs --service inference --correlate-deployments
```

If a deployment correlates with the spike → rollback candidate.

### 3. Check GPU/CPU utilization

```bash
# GPU memory pressure causes swapping and latency spikes
kubectl top pods -n inference
nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv
```

### 4. Check input distribution

```bash
# Longer inputs = longer inference
irk drift-check --model <name> --metric input_token_length
```

If input lengths have increased → check upstream data pipeline or customer usage patterns.

### 5. Check concurrent request volume

```bash
# Queuing causes latency spikes under load
irk analyze-logs --service inference --metric concurrency
```

## Common Root Causes

1. **GPU memory pressure** — batch size too large or model too big for available VRAM
2. **Input length increase** — customer sending longer documents without chunking
3. **Cold start after scaling event** — new replicas loading model weights
4. **Upstream dependency slow** — vector retrieval or reranking adding latency
5. **Token budget exhaustion** — rate limiting from LLM provider causing retries

## Resolution

| Root Cause | Fix |
|------------|-----|
| GPU memory | Reduce batch size or scale horizontally |
| Long inputs | Add input truncation or chunking guardrail |
| Cold start | Pre-warm replicas, increase min replicas |
| Upstream slow | Check retriever latency, add timeout + fallback |
| Rate limiting | Check provider dashboard, spread load across keys |
