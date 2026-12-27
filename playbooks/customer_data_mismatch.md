# Playbook: Customer Data Mismatch

**Trigger:** Customer reports seeing wrong, stale, or another customer's data

## Severity Assessment

| Condition | Severity |
|-----------|----------|
| Cross-tenant data leak (seeing other customer's data) | **P0** — drop everything |
| Customer seeing their own stale data | P2 |
| Minor inconsistency in non-critical field | P3 |

## ⚠️ Cross-Tenant Leak Protocol

If a customer is seeing **another customer's data**, this is a P0 security incident:

1. **Immediately** isolate the affected customer's deployment
2. Page security on-call and engineering lead
3. Preserve all logs — do NOT redeploy until root cause is found
4. Notify affected customers per incident response policy
5. Document timeline for post-mortem

## Diagnosis Steps

### 1. Verify the report

```bash
# Reproduce the query the customer reported
irk query --customer <customer_id> --input "<customer's exact query>"

# Compare results with what they saw
# Check tenant_id on every returned document
```

### 2. Check tenant isolation

```bash
# Verify collection-level isolation in vector store
curl -s <qdrant_endpoint>/collections | jq '.result.collections[].name'

# Check that filters include tenant_id
grep -r "tenant_id\|customer_id" src/rag/ --include="*.py"
```

### 3. Check data freshness

```bash
irk pipeline-check --customer <customer_id>

# When was their data last indexed?
# Is the stale data from a known older version?
```

### 4. Check for cache contamination

```bash
# Shared caches can serve wrong tenant's data if key doesn't include tenant_id
grep -r "cache\|redis\|lru" src/ --include="*.py" -l

# Check cache key format — must include customer/tenant ID
```

### 5. Check recent config changes

```bash
irk audit --customer <customer_id> --window 7d
```

## Common Root Causes

1. **Missing tenant filter in retrieval** — vector search not scoped to customer
2. **Cache key missing tenant ID** — shared cache serving cross-tenant results
3. **Stale embeddings** — data updated but vectors not re-indexed
4. **Wrong collection** — config pointing to incorrect vector collection
5. **Shared index without partition** — multi-tenant index with broken filtering

## Resolution

| Root Cause | Fix |
|------------|-----|
| Missing filter | Add mandatory tenant_id filter to all retrieval paths |
| Cache leak | Include tenant_id in all cache keys, flush affected cache |
| Stale data | Re-run ingestion pipeline for affected customer |
| Wrong collection | Fix config, verify with test query |
| Shared index | Migrate to per-tenant collections or add partition enforcement |
