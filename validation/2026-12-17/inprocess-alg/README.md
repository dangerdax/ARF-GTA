# Verified reuse prototype — sandbox validation

Upstream snapshot: dangerdax/ARF-GTA, research/evidence-local-2026-12-17, 6a8e121932a56bd2a5694596be7639f4106cadd3. Source/docs and needed historical fixture files were retrieved through the authenticated GitHub connector and verified against the upstream Git blob SHA. This is not a full Git clone; historical binary archives and unrelated validation files are omitted. No remote refs modified.

Baseline regression: 59/59 passed. Expanded regression: 63/63 passed. Includes live warmed-cache raw/projection/seal tampering, append/retry/collision rollback, restart, authorization, cross-scope selection, bounded eviction. Original production relayfabric/ untouched.

**Decision: NO-GO for superiority or release. GO for further controlled research.**

## Design
Reuse authenticated projection row metadata only when the exact (digest, value, size, alert, tag) tuple matches the previously authenticated tuple for that scope and ID. Rehash every raw observation on every query, verify inventory count and scope seal, and reuse the manifest only when the ordered identity/digest tuple is unchanged. Use raw bytes from the immediately verified transaction for selected output. Bound metadata cache to 64 scopes; no persistent decoded response objects or metadata authority. Every query still uses existing auth and SQLite read transaction. Conventional EqualReuseSource is granted exactly the same ReuseLedger.

## Benchmark boundaries
ALG_INPROCESS: original five workload generators; explicit direct/relay modes ensure equal result representation; only outer response JSON/gzip and socket communication removed by replacing the output encoder with identity in the isolated process. Canonical evidence serialization/hashing remains. Original auto gzip-based route decision is intentionally not evaluated in this boundary. Ingest and query separately recorded, 512 nodes, 30 rounds, append at midpoint, seed 2029. Paired median and exploratory bootstrap interval across rounds; rounds are not independent host replicates. No concurrency, memory or energy claims.

DEPLOY_MULTIPROCESS: same matched representation and fixtures, real separate TCP workers, framed gzip responses, 512 nodes, 6 rounds, seed 2029. Client and handler CPU summed, excludes startup/kernel/oracle; six round intervals are exploratory only. Client wire differences for selected routes may reflect different JSON envelope/token serialization; no network superiority claim.

## Results
| workload | ALG ratio vs original ARF | ALG ratio vs fused projection | ALG ratio vs equal reuse | DEPLOY ratio vs original ARF | DEPLOY ratio vs equal reuse |
|---|---:|---:|---:|---:|---:|
| telemetry | 0.317 | 0.794 | 1.027 | 0.198 | 1.123 |
| compressible | 0.325 | 0.844 | 1.020 | 0.414 | 1.128 |
| high_alert | 0.367 | 0.782 | 1.013 | 0.282 | 1.045 |
| full_retrieval | 0.488 | 0.789 | 1.033 | 0.935 | 0.987 |
| small_records | 0.488 | 0.643 | 1.014 | 0.575 | 1.071 |

Ratios below 1 favor reuse. Measured query oracle responses: ALG 8400; DEPLOY 1680; unchanged historical harness 840. All completed with no mismatches.

## Reproduce
```bash
python -m unittest discover -s tests -v
python -m evaluation.inprocess_bench --nodes 512 --rounds 30 --seed 2029 --output algorithm.json
python -m evaluation.inprocess_bench --boundary DEPLOY_MULTIPROCESS --nodes 512 --rounds 6 --seed 2029 --output deployment.json
python -m evaluation.benchmark --nodes 512 --repeats 3 --seed 2029 --include-projection --output historical-harness.json
```

Pilot-algorithm.json is exploratory, generated before the timing-wrapper cleanup. The final algorithm result is the one to cite. The historical harness was separately rerun unchanged; it does not contain the new candidate. No auto-negotiation advantage is asserted.

## Remaining research
1. Profile raw SHA/SQLite row materialization, selection and compression separately; look for shared verified snapshot work across simultaneous authorized consumers without dropping per-snapshot integrity requirements.
2. Introduce a conventional shared-snapshot/materialized-view baseline with identical authentication, freshness and durability; charge ingest, invalidation and memory.
3. Preregister independent-seed multi-host results with fixed gates and real workload overlap; do not lower the gate or publish an advantage based on the original ARF comparator alone.
4. Current design does not prove whole valid-snapshot rollback detection, external-source freshness, production authorization, or distributed concurrency. Cache is process-local; restart reconstructs it. No hardware or commercial advantage established.
