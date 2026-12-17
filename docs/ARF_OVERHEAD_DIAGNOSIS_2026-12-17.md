# ARF v0.3.0 Overhead Diagnosis — 2026-12-17

Research branch only; no version increment. [Complete profile, controlled experiment, and evidence](../validation/2026-12-17/lean-path/README.md).

- Original sparse-telemetry query CPU: direct gzip 45%, SQLite read 35% in instrumented valid-query replay; compressible workload SQLite 62%. No single-cause explanation.
- Index-only experiment reduced in-process query CPU 26–60%; the combined lean experiment reduced measured end-to-end query CPU 31–83% across two seeds, with all 7,680 measured query results independently verified and 37/37 tests passing.
- Same query bytes as tuned SQL source and higher CPU on every tested workload/seed. Economic superiority gate remains **not passed**. Closest case is full retrieval at 1.021x tuned CPU (seed 2027).
- Next: investigate transactionally bound canonical evidence projection to avoid repetitive JSON decode/validation/re-encode while retaining integrity and exact summary semantics; no unproven trust weakening. Compare against equally tuned/cached source. Consented sanitized shadow data pending.

The lean experiment changes automatic routing from actual gzip-size selection to a conservative raw-size heuristic. Full/explicit/forced direct and exact summary/record semantics preserved; do not merge it into the product without evaluating policy tradeoffs and withheld data. See the full evidence log for limitations.
