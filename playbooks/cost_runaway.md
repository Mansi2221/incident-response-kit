# Playbook: LLM Cost Runaway

**Trigger:** Daily LLM API spend > 2x the 7-day average, or monthly budget > 80% consumed with 10+ days remaining

## Severity Assessment

| Condition | Severity |
|-----------|----------|
| Spend rate will exceed monthly budget within 24h | P1 |
| Spend > 3x daily average | P1 |
| Spend > 2x daily average | P2 |
| Gradual increase trending toward budget limit | P3 |

## Diagnosis Steps

### 1. Identify the cost spike source

```bash
# Break down cost by customer and model
irk analyze-logs --service inference --metric cost_breakdown --window 24h

# Which customer is driving the spend?
# Which model (gpt-4, claude-3, embeddings) is the primary cost driver?
```

### 2. Check for runaway loops

```bash
# Look for unusually high request counts from a single source
irk analyze-logs --service inference --metric requests_per_customer --window 6h

# Check for retry storms
irk analyze-logs --service inference --filter "retry\|loop\|recursive" --window 6h
```

### 3. Check token usage patterns

```bash
# Are prompts or completions unusually long?
irk drift-check --model <name> --metric token_usage

# Average tokens per request — compare to baseline
irk analyze-logs --service inference --metric avg_tokens --group-by customer
```

### 4. Check for prompt injection attacks

```bash
# Adversarial prompts can trigger expensive completions
irk analyze-logs --service inference --filter "ignore previous\|system prompt\|jailbreak" --window 24h
```

### 5. Review recent config changes

```bash
# Did someone change max_tokens, temperature, or model selection?
irk audit --filter config_change --window 7d
```

## Common Root Causes

1. **Retry storm** — failed requests retrying without backoff, multiplying cost
2. **Missing max_tokens** — completions running to model's context limit
3. **Model upgrade without cost review** — switching from GPT-3.5 to GPT-4 without adjusting budgets
4. **Customer usage spike** — legitimate but unexpected increase in queries
5. **Prompt injection** — adversarial inputs causing expensive multi-turn loops
6. **Embedding re-index** — full re-indexing of large corpus without batching

## Immediate Mitigation

```bash
# Apply emergency rate limit per customer
irk rate-limit --customer <customer_id> --max-rpm 10

# Switch to cheaper model temporarily
irk config-override --customer <customer_id> --model gpt-4o-mini

# Enable cost guardrail
irk guardrail enable cost_cap --daily-limit 500
```

## Resolution

| Root Cause | Fix |
|------------|-----|
| Retry storm | Add exponential backoff, circuit breaker |
| Missing max_tokens | Set default max_tokens in config (e.g., 2048) |
| Model upgrade | Adjust per-customer budgets, add cost approval gate |
| Usage spike | Contact customer, discuss usage tiers |
| Prompt injection | Add input guardrails, block adversarial patterns |
| Re-index | Use incremental indexing, schedule during off-peak |
