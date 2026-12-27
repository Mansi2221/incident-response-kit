# Playbook: Embedding Pipeline Stale

**Trigger:** Vector store last indexed > 2x expected freshness interval

## Severity Assessment

| Condition | Severity |
|-----------|----------|
| Customer-facing search returning outdated results | P1 |
| Pipeline stale but no customer complaints yet | P2 |
| Scheduled re-index missed but data rarely changes | P3 |

## Diagnosis Steps

### 1. Check pipeline status

```bash
irk pipeline-check --customer <customer_id>

# Look for:
# - vector_store status: stale
# - ingestion status: down or stale
# - dead_letter_queue depth > 0
```

### 2. Check the ingestion job

```bash
# Is the job running? Is it stuck?
kubectl get jobs -n data-pipeline
kubectl logs job/embedding-pipeline-<customer> -n data-pipeline --tail=100
```

### 3. Check source data connectivity

```bash
# Can we reach the customer's data source?
curl -s -o /dev/null -w "%{http_code}" <customer_data_endpoint>

# Check credentials haven't expired
irk audit --customer <customer_id> --filter credential_refresh
```

### 4. Check embedding model availability

```bash
# Is the embedding endpoint healthy?
curl -s <embedding_endpoint>/health

# Check for rate limits or quota exhaustion
irk analyze-logs --service embedding --window 2h
```

### 5. Check vector store capacity

```bash
# Is the vector DB full or under maintenance?
curl -s <qdrant_endpoint>/collections/<collection>/info | jq '.result.points_count'
```

## Common Root Causes

1. **Credential expiry** — customer API keys or OAuth tokens expired
2. **Source data unreachable** — customer firewall change or endpoint moved
3. **Embedding model rate limited** — too many documents hitting API limits
4. **Vector DB at capacity** — collection hit storage or point limit
5. **Job scheduler down** — Kubernetes CronJob or Airflow DAG failed silently

## Resolution

| Root Cause | Fix |
|------------|-----|
| Credentials | Rotate keys, notify customer, add expiry alerting |
| Source unreachable | Contact customer IT, verify allowlist |
| Rate limited | Add backoff, batch embeddings, request quota increase |
| DB capacity | Archive old vectors, increase storage, optimize dimensions |
| Scheduler | Restart scheduler, re-create CronJob, check RBAC |
