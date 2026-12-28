---
name: benchmark-checklist
description: >-
  Vet latency, throughput, document-size, and token-cost measurements before reporting or acting on them.
  Derived from cursor/plugins pstack/skills/benchmark-checklist.
---

# Benchmark checklist

Before trusting or reporting any latency, payload size, cost, or throughput figure:

1. **Write the exact claim and budget target** upfront (for example: "`@TruePnLBot` webhook returns audit card under `5,000 ms` p95; Firestore rollup document stays under `12,288 bytes`").
2. **Name the limiter**: Identify whether wall-clock time or cost is bound by LLM TTFT, broker candle HTTP RTT, Firestore transaction contention, or JSON serialization.
3. **Count errors and verify work happened**: Confirm zero silent error responses, zero skipped records, and non-empty verified outputs inside the timed region.
4. **Test realistic payloads**: Benchmark against 90-day high-churn channel histories (`10+` calls/day, multi-leg forks, and full 5-badge scorecards), not toy 2-trade fixtures.
