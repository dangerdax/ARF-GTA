# Verified canonical evidence projection — measured results

**2026-12-17 | Isolated research branch | ARF-GTA — Greg Thomas Allen**

**Decision: retain experiment; do not merge.** The candidate reduces repeated query CPU while preserving exactness in this test. It does not demonstrate a general economic advantage over the strongest conventional comparison. Equivalent conventional precomputation captures substantially the same improvement. Against the unchanged tuned SQL baseline all ten workload/seed combinations still cost more CPU at identical query bytes. No version change.

## Correctness and measurement boundary

- 43/43 automated tests pass. The projection suite adds six methods, including 28 tamper subcases (14 each for ARF and conventional SQL projection), independent metadata derivation in all three projection arms, collision/restart/retry cases, missing/wrong key, stale result denial, independent transport bypass and abrupt pre-commit process exit in both projected storage implementations.
- 13,440 measured queries across the two synthetic seeds (6,720 per seed, 1,920 projected ARF queries in total); zero oracle mismatches. Warmup verification excluded from those counts. Each seed: 4,096 logical sources/64 scopes per workload, five workloads, 3 queries per scope, 7 arms. All original observation/summary semantics, oracle and production source unchanged.
- CPU = client process plus request-handler process CPU, excluding separately recorded oracle verification, process startup, accept-loop, kernel and instrumentation overhead. Bytes = actual successful application TCP frames in both directions including four-byte frame prefixes. Latency per query is available in p95 columns/JSON. Serial loopback only, no power/financial estimates, concurrent users, scale-out or live traffic.
- Same database index and authenticated projection/seal for both conventional projection arms and ARF, identical raw hashing on every query. The conventional fused arm avoids extra SQL scans as well. Prior tuned baseline unchanged; it checks raw digest but does not receive the stronger authentication seal. See [protocol and integrity limits](../../../docs/VERIFIED_CANONICAL_PROJECTION_2026-12-17.md).
- Synthetic shadow replay smoke passed: refused missing confirmation; seven verified arms on consent-flagged synthetic fixture; aggregate-only output. Actual consented workload is still pending.

## Query CPU — individually measured seeds

Mean CPU milliseconds per successful query (lower is better). Reductions relative to lean ARF in the last column.

| Seed | Workload | Lean | ARF projected | Tuned SQL | Projected SQL | Projected fused conventional | Reduction vs lean |
|---|---|---:|---:|---:|---:|---:|---:|
| 2026 | telemetry | 2.075 | 1.316 | 1.028 | 1.261 | 1.294 | 36.6% |
| 2026 | compressible | 1.913 | 1.197 | 0.945 | 1.190 | 1.190 | 37.4% |
| 2026 | high_alert | 3.373 | 2.747 | 2.512 | 2.956 | 2.818 | 18.5% |
| 2026 | full_retrieval | 8.447 | 7.781 | 7.178 | 7.826 | 7.811 | 7.9% |
| 2026 | small_records | 1.049 | 0.842 | 0.567 | 0.825 | 0.831 | 19.8% |
| 2027 | telemetry | 1.973 | 1.287 | 0.935 | 1.295 | 1.254 | 34.8% |
| 2027 | compressible | 1.861 | 1.205 | 0.910 | 1.154 | 1.128 | 35.3% |
| 2027 | high_alert | 3.524 | 2.969 | 2.753 | 2.946 | 3.106 | 15.8% |
| 2027 | full_retrieval | 8.604 | 8.229 | 7.540 | 8.214 | 7.972 | 4.4% |
| 2027 | small_records | 1.049 | 0.863 | 0.522 | 0.843 | 0.819 | 17.8% |

## Ingestion and amortization

Mean ingest CPU milliseconds per 64-record scope. Break-even is the estimated number of repeated queries per scope needed for the projected ARF query savings to offset its extra mean ingest CPU relative to lean ARF. This is a fixture-specific arithmetic estimate, not a production prediction. The final two columns report total measured CPU (one ingest per scope + three queries per scope) as projected ARF / conventional baseline ratios, not query-only costs.

| Seed | Workload | Lean ingest | Projection ingest | Tuned ingest | Fused ingest | Queries to recover vs lean | Replacement vs tuned (×) | Replacement vs fused (×) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 2026 | telemetry | 3.80 | 4.37 | 3.89 | 4.17 | 0.75 | 1.19 | 1.03 |
| 2026 | compressible | 2.80 | 3.55 | 2.43 | 3.39 | 1.05 | 1.36 | 1.03 |
| 2026 | high_alert | 2.83 | 3.65 | 2.95 | 4.07 | 1.32 | 1.13 | 0.95 |
| 2026 | full_retrieval | 2.88 | 3.56 | 2.70 | 3.27 | 1.03 | 1.11 | 1.01 |
| 2026 | small_records | 1.33 | 2.01 | 1.14 | 1.75 | 3.27 | 1.59 | 1.07 |
| 2027 | telemetry | 2.93 | 3.78 | 2.94 | 3.87 | 1.23 | 1.33 | 1.00 |
| 2027 | compressible | 3.21 | 3.63 | 2.98 | 3.74 | 0.65 | 1.27 | 1.02 |
| 2027 | high_alert | 3.04 | 3.49 | 2.76 | 3.52 | 0.80 | 1.12 | 0.96 |
| 2027 | full_retrieval | 3.37 | 4.15 | 3.25 | 4.20 | 2.08 | 1.11 | 1.03 |
| 2027 | small_records | 1.27 | 1.90 | 1.08 | 1.82 | 3.42 | 1.70 | 1.05 |

- Query CPU improvement vs lean: 4.4–37.4% across all ten cases. Query bytes identical to tuned and both projected conventional comparators in all cases: True.
- Replacement (ingest + three queries per scope) vs tuned: 1.11–1.70× CPU. Relative to fused conventional projection: 0.95–1.07× CPU. Fused query-only ratio: 0.96–1.07×. Small differences are not standalone evidence of superiority; two synthetic seeds on one host do not provide confidence intervals or independent replication.
- Mirror cost (original source ingest + candidate ingest + candidate queries vs source ingest + tuned queries): 1.22–2.11× CPU, 1.37–1.99× framed bytes. A true concurrent shadow adds baseline queries too; this is the smaller incremental-mirror scenario.
- The prototype still authenticates/hashes each full raw scope on every query. Ingest spends extra CPU to persist the projection and seal. This design does not avoid raw IO; persistence footprint, memory, parallelism and cold-cache investigation are outside this cycle.
- Key and trusted-ingest boundary: database-only tampering is detected relative to the intact authenticated inventory and external key. Whole valid snapshot rollback cannot be detected in isolation; independent expected-snapshot verification rejects stale outputs. No production security guarantee.

## Disposition and next research hypothesis

Keep both lean and projection branches as documented experiments. Do not treat an implementation improvement as architectural novelty. The credible next question is whether several independently authorized consumers can share an already verified exact computation instead of repeating it. Test against conventional shared cache/materialized query and source-side reduction alternatives with equivalent validity/invalidation and integrity. Measure total cost across consumers, update/invalidation, fan-out bytes and source versus mirror ingestion. Do not start distributed or evidence-local placement features until this research question is specified and tested. No claim of economic advantage or investor performance claim yet.

## Evidence files

- [summary.csv](summary.csv): seed/workload metrics, query and ingestion bytes, CPU, p95 latency, replacement/mirror ratios and amortization.
- [tests.txt](tests.txt): exact test log; [shadow_smoke.txt](shadow_smoke.txt): synthetic-only consent and redaction checks.
- [benchmark.seed2026.json](benchmark.seed2026.json) and [benchmark.seed2027.json](benchmark.seed2027.json): aggregate results, comparisons, seed and environment.
- Complete per-request samples (gzip archives, reproducible commands in protocol). Raw decompressed and compressed hashes verified locally:

| Raw sample archive | Raw bytes | Gzip bytes | Raw SHA-256 | Archive SHA-256 |
|---|---:|---:|---|---|
| [benchmark.seed2026.raw.json.gz](benchmark.seed2026.raw.json.gz) | 3418745 | 213677 | `468e75bc10f15cb61a6659e1e89c5f6a20c300b3c03e107d107b8a2aceb68052` | `056beaf38d9cc0d502a4930bc0ca2b2ac43bb882ac928973cea9a8062ac128dd` |
| [benchmark.seed2027.raw.json.gz](benchmark.seed2027.raw.json.gz) | 3418682 | 213613 | `4de6e2b82c37eb17241a79963440372377d3b5bc1c7e7cebc048cdd17d87bcd4` | `3637bb2a1d2d775ace6c9a4e02ac3fd08538347e652902933c4e50d560f8b8dc` |
