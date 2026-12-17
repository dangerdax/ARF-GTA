# Shared verified snapshot + lossless evidence union — measured results

**ARF-GTA | Greg Thomas Allen | 2026-12-17 | isolated research branch**

**Decision:** shared computation plus the normalized union envelope materially reduce broker-to-source costs compared with individual queries at fan-out. Equivalent conventional implementations achieve similar results. This is useful software engineering evidence, not a unique ARF economic advantage. Retain the research branch; no release or merge.

## Correctness and scope

- 49/49 automated tests passed. New tests exercise distinct authorized demands and forced full retrieval, entire-batch rejection for denied/malformed demands and unknown IDs, stale snapshot avoidance after append/restart, corruption of omitted evidence after a successful batch, bounds and union reconstruction faults. The 43 prior tests including projection tamper and crash cases remain intact.
- Initial six-arm comparison: 25,440 oracle-verified consumer responses, zero mismatches. Final nine-arm comparison (includes three lossless union variants): 38,160 oracle-verified consumer responses, zero mismatches; each arm evaluates identical consumer tasks at each cohort size. Total 63,600 measured exact responses across the two stages. These are per-consumer logical results, not independent network requests.
- Five existing synthetic workload types, 512 logical sources / eight scopes per workload, cohorts of 1, 4, 16 and 32, two seeds, one cohort per scope and level. This is smaller than the previous 4,096-node projection experiment; scope size unchanged. No customer data.
- All experimental arms run separate source stores/processes except that serial and batched modes of a given backend intentionally share their source. Same credentials/ACL model for shared arms. Same projection + integrity logic for ARF and projected conventional variants; raw conventional and original SQL use raw digest checks only. None has a real external freshness anchor.
- CPU is caller + handler process CPU (including union decoder/reconstruction), oracle CPU and OS/kernel/accept-loop/startup excluded. Successful framed TCP bytes between trusted local broker and source, including both directions; **downstream consumer traffic, dispatch/serialization, batch collection delay, concurrency, persistent caching and real-workload costs not measured**. Batch can be pregrouped artificially here; live workloads may not realize the same savings.
- No cost weights, energy or model-token assumptions. Main and product version remain unchanged. Original observation and summary contracts and oracle unchanged.

## 32-consumer cohorts — CPU and bytes

Mean measured CPU ms per verified consumer response. Lower is better. Original tuned SQL serial has no additional broker-specific credential envelope, so is retained as a strong reference. Equivalent projected and raw alternatives receive the same union format and share computation.

| Seed | Workload | Tuned serial | ARF expanded batch | ARF union | Conventional projected union | Conventional raw union |
|---|---|---:|---:|---:|---:|---:|
| 2026 | telemetry | 0.859 | 0.132 | 0.092 | 0.128 | 0.093 |
| 2026 | compressible | 0.797 | 0.081 | 0.070 | 0.062 | 0.051 |
| 2026 | high_alert | 2.362 | 1.787 | 0.277 | 0.299 | 0.259 |
| 2026 | full_retrieval | 7.390 | 6.614 | 0.318 | 0.412 | 0.306 |
| 2026 | small_records | 0.488 | 0.051 | 0.046 | 0.053 | 0.034 |
| 2027 | telemetry | 0.733 | 0.118 | 0.082 | 0.085 | 0.071 |
| 2027 | compressible | 0.738 | 0.077 | 0.065 | 0.063 | 0.045 |
| 2027 | high_alert | 2.485 | 1.993 | 0.289 | 0.264 | 0.247 |
| 2027 | full_retrieval | 7.507 | 6.630 | 0.325 | 0.312 | 0.314 |
| 2027 | small_records | 0.494 | 0.048 | 0.044 | 0.042 | 0.032 |

Mean framed bytes per verified consumer response (rounded). Only broker-to-source transport.

| Seed | Workload | Tuned serial | ARF expanded batch | ARF union | Conventional projected union | Conventional raw union |
|---|---|---:|---:|---:|---:|---:|
| 2026 | telemetry | 1926 | 874 | 717 | 717 | 717 |
| 2026 | compressible | 450 | 154 | 150 | 150 | 150 |
| 2026 | high_alert | 22160 | 18478 | 2528 | 2528 | 2528 |
| 2026 | full_retrieval | 78520 | 77975 | 4134 | 4134 | 4134 |
| 2026 | small_records | 458 | 156 | 156 | 156 | 156 |
| 2027 | telemetry | 1928 | 829 | 645 | 645 | 645 |
| 2027 | compressible | 451 | 154 | 149 | 149 | 149 |
| 2027 | high_alert | 22294 | 20289 | 2575 | 2575 | 2575 |
| 2027 | full_retrieval | 78546 | 77997 | 4135 | 4135 | 4135 |
| 2027 | small_records | 459 | 155 | 154 | 154 | 154 |

- At 32 consumers, ARF union versus tuned serial: CPU reduction 88.3–95.7%; framed byte reduction 62.8–94.7%. With one ingest per scope plus the 32-consumer cohort, CPU ratio 0.06–0.26x and byte ratio 0.10–0.94x. Mirror and downstream cost not included.
- ARF union relative to equivalent projected conventional union: 0.72–1.13x CPU at cohort 32. Relative to raw conventional union: 0.99–1.47x CPU. These are small-host synthetic point measurements without confidence intervals. The raw alternative lacks authenticated scope seal; equivalent projected alternative remains the integrity-matched comparison.
- Shared compaction is not inherently ARF-specific. Compare all three union arms, not just the individual tuned baseline. Giving conventional alternatives identical batching and union reuse removes the apparent exclusive advantage. Reduced raw IO, persistent invalidation and actual independent consumer delivery are unproven.

## Fan-out scaling

For each level, minimum and maximum CPU/byte reduction vs tuned serial across both seeds and the five workloads. Negative = more expensive. This avoids selectively reporting the best case.

| Consumers | CPU reduction range | Byte reduction range |
|---|---:|---:|
| 1 | -77.3–11.1% | -31.6–-0.4% |
| 4 | 54.9–71.8% | 38.5–73.2% |
| 16 | 80.9–92.5% | 56.5–91.7% |
| 32 | 88.3–95.7% | 62.8–94.7% |

## Disposition

Retain the shared-snapshot/union experiment and equivalent competitors. Next: measure consumer arrival and overlap distributions and independently delivered results on a consented, sanitized dataset; make the end-to-end boundary include queueing, dispatch and downstream network/serialization. Compare against source-side shared caching and conventional union grouping with the same validation and invalidation. Only then evaluate evidence-local computation placement and calibrated routing. The corrected routing stability specification is saved but not implemented. No public release, production security or commercial superiority claim.

## Evidence

- [summary.csv](summary.csv): every seed/workload/cohort/arm, exact CPU/bytes, mean cohort service wall, ingestion-adjusted totals. [tests.txt](tests.txt): full test log.
- Initial six-arm aggregate JSON ([2026](initial.seed2026.json), [2027](initial.seed2027.json)); final nine-arm aggregate JSON ([2026](union.seed2026.json), [2027](union.seed2027.json)).
- Complete inspectable per-request measurement CSVs below. Each includes original synthetic scope label, arm, ordered sample ordinal, cohort, exact framed bytes, CPU, wall time, and reconstruction/verification timings (blank reconstruction where absent in initial run). Ingest samples included. All values checked against the original local JSON. No credentials, observation payloads or confidential data. The connector rejected the opaque compressed upload; these CSVs preserve the measurement records without transmitting opaque archives.
- [Research protocol](../../../docs/SHARED_SNAPSHOT_RESEARCH_PROTOCOL_2026-12-17.md) and [routing specification](../../../docs/ROUTING_STABILITY_RESEARCH_SPEC_2026-12-17.md).

| Sample file | Records | SHA-256 |
|---|---:|---|
| [initial.seed2026.telemetry.samples.csv](initial.seed2026.telemetry.samples.csv) | 1400 | `0f9baa2b0d04c2f746aeb1679aac4951f03b872687ac41a8ece6a15681b40a46` |
| [initial.seed2026.compressible.samples.csv](initial.seed2026.compressible.samples.csv) | 1400 | `1a1f8a6c257257768ea4d01195aa9c536f1ad0ebf6abf72054f76d0a7d84b39c` |
| [initial.seed2026.high_alert.samples.csv](initial.seed2026.high_alert.samples.csv) | 1400 | `c6506557f17ad22239f04912fd35892f62002cfd832ed69a350ec6f3893fb0d5` |
| [initial.seed2026.full_retrieval.samples.csv](initial.seed2026.full_retrieval.samples.csv) | 1400 | `74baf90fb2b699af2e87a3b635fa44f9e0ff7fe0029ea935b7d61cc92fed36c5` |
| [initial.seed2026.small_records.samples.csv](initial.seed2026.small_records.samples.csv) | 1400 | `bb447d1426514a6d3f89c73dc2d263c9c6d1d8b121dd0fc4bbef5361f93d7288` |
| [initial.seed2027.telemetry.samples.csv](initial.seed2027.telemetry.samples.csv) | 1400 | `39c8d220fed032fc9037a6c41241451b0fae3284d8b312ae135c1eb18c43088f` |
| [initial.seed2027.compressible.samples.csv](initial.seed2027.compressible.samples.csv) | 1400 | `943729a756601d5f11caaa146488adf7d8c7e18ffe7d4d307beb0565c375633f` |
| [initial.seed2027.high_alert.samples.csv](initial.seed2027.high_alert.samples.csv) | 1400 | `382231258148b100f93ab2ede82bde43cf1dcbe92d127b5f04436284de58069f` |
| [initial.seed2027.full_retrieval.samples.csv](initial.seed2027.full_retrieval.samples.csv) | 1400 | `184cc0cb87042a7972506b8f5147fc8594d5d9cb3fed4bd431c0d681fb9c268c` |
| [initial.seed2027.small_records.samples.csv](initial.seed2027.small_records.samples.csv) | 1400 | `fd9c9bc2db76d92e9ef0b0c6ceb83e1e0c1a44b87495fbef83e5a432a20d969c` |
| [union.seed2026.telemetry.samples.csv](union.seed2026.telemetry.samples.csv) | 1496 | `6081828eac716e7a5884cb3937b0f69625bb7efc7ac52b68b95fd2a23cad9e06` |
| [union.seed2026.compressible.samples.csv](union.seed2026.compressible.samples.csv) | 1496 | `d8dd588cd22fda420fa0fe4baaa382f6b3c977eaf3499ad1eca46267e0b46930` |
| [union.seed2026.high_alert.samples.csv](union.seed2026.high_alert.samples.csv) | 1496 | `0335711be1909e83e14022d913f0310bbadb89ba32fb7ee17469f4f9ee88777f` |
| [union.seed2026.full_retrieval.samples.csv](union.seed2026.full_retrieval.samples.csv) | 1496 | `9faadf4885a0a3bad9fb3a0ea340e4fac07dead1c99efee79dd42eeacaa431b7` |
| [union.seed2026.small_records.samples.csv](union.seed2026.small_records.samples.csv) | 1496 | `c8e9489a95c98717f5339d292cb4bc4b96852c527cd4b7299bdca913c95e2ee8` |
| [union.seed2027.telemetry.samples.csv](union.seed2027.telemetry.samples.csv) | 1496 | `3d796890ba6b2ab1b427c025d8fb3f9da9dbcde9ce6f24f3c25a7016e73445e3` |
| [union.seed2027.compressible.samples.csv](union.seed2027.compressible.samples.csv) | 1496 | `e797b9eba5ad85899d526963ef211bf43c41951be198d57daa86f1b0e25db4c8` |
| [union.seed2027.high_alert.samples.csv](union.seed2027.high_alert.samples.csv) | 1496 | `7ea48d6a3873b5f07d839cfb63328feb5655fba8ec017bce13bfbb8d7c92cdea` |
| [union.seed2027.full_retrieval.samples.csv](union.seed2027.full_retrieval.samples.csv) | 1496 | `30020cc0f7ea15c2449198f16dc6c31af78a3b511f14a941a3381640eb517a65` |
| [union.seed2027.small_records.samples.csv](union.seed2027.small_records.samples.csv) | 1496 | `994eead6450eecea50569eed387d8b1491da35ce9dc95b4903a814aa5870e1a0` |
