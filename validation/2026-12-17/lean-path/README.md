# ARF v0.3.0 overhead diagnosis — 2026-12-17

**Research branch only.** Original product remains v0.3.0 and main stays at the independent proof baseline. No product source, schema, observation/summary fidelity or original benchmark changes. Candidate in evaluation/lean_candidate.py is not a shipped product.

## 1. Reproducible hot-path diagnosis

Instrumented replay of the actual original query stages; 320 query responses (64 each across five synthetic workloads) were byte-for-byte identical to original DataPlane and passed the independent oracle. Stage timing is process CPU inside a valid-query replay, not endpoint timings; auth, metrics, socket and ingest are excluded and timing probes add overhead. Summary-other includes probe setup. For full retrieval unused relay stages are zero by design; route-decision is zero there.

| Stage share of instrumented CPU | Telemetry | Compressible | High alert | Full retrieval | Small records |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SQLite read | 35.41% | 62.14% | 32.48% | 37.63% | 23.53% |
| Read JSON decode | 3.74% | 6.27% | 3.05% | 3.35% | 14.54% |
| Raw SHA-256 | 1.41% | 2.37% | 1.24% | 1.52% | 4.00% |
| Observation validation | 2.26% | 3.87% | 2.17% | 2.36% | 8.49% |
| Canonical summary JSON | 4.59% | 7.57% | 4.18% | 4.45% | 16.15% |
| Summary SHA-256 | 1.29% | 2.16% | 1.16% | 1.31% | 3.96% |
| Summary other incl. instrumentation | 1.82% | 2.86% | 1.56% | 1.60% | 10.14% |
| Direct object | 0.01% | 0.01% | 0.01% | 0.01% | 0.05% |
| Direct JSON | 3.13% | 5.27% | 2.78% | 3.31% | 5.17% |
| Direct gzip | 45.10% | 6.12% | 40.39% | 44.17% | 7.62% |
| Relay selection/object | 0.13% | 0.13% | 0.15% | 0.00% | 0.43% |
| Relay JSON | 0.25% | 0.29% | 0.95% | 0.00% | 0.83% |
| Relay gzip | 0.57% | 0.49% | 9.57% | 0.00% | 3.83% |
| Decision | 0.12% | 0.19% | 0.12% | 0.00% | 0.44% |
| Frame | 0.06% | 0.07% | 0.06% | 0.09% | 0.12% |
| Query and envelope | 0.11% | 0.18% | 0.14% | 0.20% | 0.71% |

Dominant costs differ by workload. Sparse telemetry: direct gzip ~45%, SQLite ~35%. Compressible: SQLite ~62%, direct gzip only ~6%. The direct object/frame/cost decision are negligible in isolation; building the direct JSON and compressing it is the waste where relay wins. Separate cProfile supports this breakdown.

**Isolated index test:** SQLite plan changed from `SCAN events USING INDEX sqlite_autoindex_events_1` to `SEARCH events USING INDEX events_scope_id_experiment (scope=?)` after adding (scope,id) index in a temporary DB. Median in-process CPU improvement: telemetry 31.0%, compressible 59.7%, high alert 32.0%, full retrieval 32.7%, small records 25.7%. 1,920 fixture query checks across both arms passed. This is an exploratory in-process measurement, not the TCP result.

## 2. Lean candidate (controlled change set)

- Add scope/id index to test database only.
- One pass verifies every stored raw digest, decodes and validates every observation, checks scope/identity, computes the exact aggregate and canonical leaf hashes once. Reuse a verified raw digest only if canonical bytes match.
- Retain only requested/alert record objects for likely relay. All records are still read and validated; only transient dictionaries are created for excluded records. Full retrieval and forced direct retain all. If automatic policy chooses direct after scanning, reread the same pinned SQL snapshot to obtain full records.
- Construct, serialize and gzip exactly one response. Explicit modes, force_direct and full fidelity work. Automatic routing policy is deliberately different: a predeclared conservative RAW-byte proxy (selected <= 50% of total and at least 128 raw bytes avoided). This does NOT guarantee original 5% actual-gzip improvement. Preserve exact result semantics, benchmark actual wire bytes, and keep this route-policy change unmerged. The heuristic was fixed before full runs.
- Remain fail closed on raw corruption, mismatched identities, auth denial and stale evidence. Separate protocol/bypass tests remain intact.

## 3. End-to-end controlled evaluation

Same independent oracle, tuned SQL source, original ARF, workload definitions and gzip framing as the original proof. Four arms (full source, tuned source, original ARF auto, lean auto), 4,096 observations/64 scopes, three queries per scope per arm, two different seeds with fresh DBs/processes. Interleave all arms and keep source/ingest/mirror cost separated. 37/37 tests (32 prior, 5 lean tests). Both seeds: 7,680 successfully verified measured query responses (3,840 per seed, 1,920 lean in total), zero mismatches. Warm-up checks separate.

| Seed | Workload | Tuned CPU ms/query | Original | Lean | CPU saved vs original | Lean/tuned CPU |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 2026 | telemetry | 1.045 | 11.705 | 2.201 | 81.19% | 2.11x |
| 2026 | compressible | 1.020 | 6.693 | 2.003 | 70.07% | 1.96x |
| 2026 | high_alert | 2.640 | 12.435 | 3.629 | 70.82% | 1.37x |
| 2026 | full_retrieval | 7.613 | 12.425 | 8.608 | 30.72% | 1.13x |
| 2026 | small_records | 0.528 | 1.572 | 0.988 | 37.13% | 1.87x |
| 2027 | telemetry | 1.178 | 12.135 | 2.053 | 83.08% | 1.74x |
| 2027 | compressible | 1.072 | 6.988 | 2.090 | 70.08% | 1.95x |
| 2027 | high_alert | 2.865 | 14.221 | 3.842 | 72.98% | 1.34x |
| 2027 | full_retrieval | 8.390 | 13.246 | 8.569 | 35.30% | 1.02x |
| 2027 | small_records | 0.523 | 1.573 | 1.022 | 35.03% | 1.95x |

Query application-wire bytes matched the tuned source exactly in all ten workload/seed combinations, and tuned used less measured CPU in all ten. Lean p95 was lower than original in every workload but higher than tuned in each. Replacement and additive mirror costs favor tuned as well. Lean reductions vs original are approximately 31–83%; closest to break-even is full retrieval at 1.021x tuned CPU (seed 2027), which is not a measured win. No money, whole-system cost, customer, energy or model claim.

## 4. Remaining gap and next research cut

Residual in-process cProfile (telemetry, 64 queries): 0.146 s total, including 0.038 s canonical encode, 0.033 s validation and 0.031 s JSON decode; gzip 0.006 s. Small records: total 0.092 s, validation 0.024 s, encode 0.022 s, decode 0.022 s. These are cumulative profiled times with instrumentation overhead, not causal effect sizes. These distinct hot operations now outweigh routing/compression. Profile a **verified canonical projection** experiment next: compute and transactionally bind validated metadata (id, scope, numeric value, raw size, canonical digest) at ingest. Preserve read-time raw hash verification and bind projections to the exact content/snapshot; any stale or corrupt metadata must fail closed. Do not skip validation or change trust assumptions without formal proof; add projection tamper/rollback/restart tests against the frozen oracle. Measure ingestion cost, query reuse break-even, and compare against an equivalently cached/indexed SQL baseline. No claim of a novel invention or competitor superiority yet.

Consented sanitized dataset is pending. The offline shadow runner accepts `--include-lean` and requires explicit consent/sanitization confirmation; tiny synthetic smoke passed and refused absent confirmation. No live source, customer workload or data upload occurred. Real-data evaluation will compare all arms using the same fidelity contract.

## 5. Artifacts / commands

- [hotpath_profile.json](hotpath_profile.json): stage shares, raw process-CPU and call counts.
- [cprofile_probe.txt](cprofile_probe.txt), [index_probe.txt](index_probe.txt), [lean_residual_probe.txt](lean_residual_probe.txt): independent exploratory diagnostics (tools run from repo root).
- [summary.csv](summary.csv): per-workload/seed summary; [benchmark.seed2026.json](benchmark.seed2026.json), [benchmark.seed2027.json](benchmark.seed2027.json): aggregate metrics and boundaries.
- [benchmark.seed2026.raw.json.gz](benchmark.seed2026.raw.json.gz), [benchmark.seed2027.raw.json.gz](benchmark.seed2027.raw.json.gz): complete compressed measurements (not raw workload data).
- [tests.txt](tests.txt): all tests; [shadow_smoke.txt](shadow_smoke.txt): synthetic smoke.

Reproduce:
```sh
python -m evaluation.hotpath_profile --nodes 4096 --seed 2026 --output profile.json
python -m evaluation.index_probe
python -m evaluation.cprofile_probe
python -m evaluation.lean_residual_probe
python -m unittest discover -s tests -v
python -m evaluation.benchmark --nodes 4096 --repeats 3 --seed 2026 --include-lean --output seed2026.json
python -m evaluation.benchmark --nodes 4096 --repeats 3 --seed 2027 --include-lean --output seed2027.json
```

Raw JSON SHA-256 before gzip:
- 2026: `6e4179f0c5a1b7132cca92794f800f303381924d629b0f1a747cb1a580c151ba`
- 2027: `852b766d09d5456549f410456ce437cc77b2b1efe2745e5b8b0ef12a5561da96`
