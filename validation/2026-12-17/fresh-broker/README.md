# Verified cache freshness and concurrent consumer delivery — measured results

**ARF-GTA | Greg Thomas Allen | 2026-12-17 | research branch**

**Decision:** preserve measured record reuse and freshness as research evidence; do not merge or assert a unique ARF advantage. The upstream-only savings do not survive unchanged when individual downstream delivery is measured. Conditional cache hints can cost more bytes than retransmitting small/compressible records. The conventional authenticated projected coalescing/cache arm obtains essentially the same benefits.

## Correctness and boundary

- 54/54 automated tests pass, including five fresh-broker methods: concurrent warm and post-append/replay, source corruption/loss, corrupt broker cache and denied credentials, bounded eviction and digest/ref failures, and overlapping write/read with a complete pre- or post-commit snapshot and fresh post-ack read.
- 10,000 independently oracle-verified consumer responses across two seeds, zero mismatches. 5,000 per seed; 128 logical sources per workload (2 x64), five workloads, 1/8/16 simultaneous consumer waves, four phases, five arms. 1,200 measured waves, 600 per seed; 2 ms maximum configured collection interval per source cohort. This is a smaller concurrency/freshness experiment, not a scale extrapolation.
- Both framed TCP legs actually measured; total CPU charges broker+consumer process once per wave plus source handler, excluding independent oracle cost. All raw records rehashed on every source transaction; projected ARF and projected conventional use same authenticated ledger/seal. Raw conventional digest-only is a lower-integrity comparator. Source updates are committed between measured waves; racing update covered by test, not throughput experiment.
- Trusted local broker; every authorized consumer separately receives original full/selected response. Source-side batch size variable; no WAN, production concurrency or external freshness anchor. Current verified snapshot freshness is not protection against complete valid database rollback. No real consented workload supplied.

## 16 simultaneous consumers — combined warm waves (both seeds, before/after append)

Mean CPU milliseconds per consumer and actual wire bytes per consumer, with two separate TCP legs. CPU and bytes are weighted by verified consumer count. The warm phases are compared directly; cold and first post-append waves remain in the CSV.

| Workload | ARF union CPU | ARF delta CPU | Conventional projected delta CPU | Conventional raw delta CPU | Upstream saving vs ARF union | Total wire saving vs ARF union |
|---|---:|---:|---:|---:|---:|---:|
| telemetry | 1.377 | 1.340 | 1.277 | 1.278 | 57.4% | 19.2% |
| compressible | 1.266 | 1.327 | 1.347 | 1.200 | -90.6% | -26.4% |
| high_alert | 3.187 | 2.746 | 2.833 | 2.664 | 79.0% | 17.5% |
| full_retrieval | 8.236 | 7.746 | 7.731 | 8.332 | 70.7% | 9.1% |
| small_records | 1.176 | 1.357 | 1.286 | 1.180 | -80.2% | -23.4% |

| Workload | Union upstream B/consumer | Delta upstream B/consumer | Delta downstream B/consumer | Delta total B/consumer | Conventional projected delta total B/consumer |
|---|---:|---:|---:|---:|---:|
| telemetry | 832 | 355 | 1652 | 2007 | 2025 |
| compressible | 199 | 379 | 482 | 861 | 817 |
| high_alert | 6167 | 1295 | 21738 | 23034 | 22947 |
| full_retrieval | 10928 | 3207 | 73972 | 77179 | 77038 |
| small_records | 199 | 359 | 484 | 843 | 831 |

## Actual grouping, cache reuse and latency

16 simultaneous arrivals are not 16 consumers per source transaction; OS scheduling and the 2 ms grouping window split arrivals. The table combines both seeds and all workloads at the 16-consumer wave level. Cache hit rate denominator is current source references, not individual consumers.

| Phase | Actual mean consumers / batch (ARF delta) | ARF delta cache ref hits | ARF delta p95 individual latency (ms) | Conventional projected delta p95 (ms) |
|---|---:|---:|---:|---:|
| cold | 7.80 | 40.4% | 38.44 | 36.20 |
| warm | 6.53 | 100.0% | 31.33 | 31.51 |
| post_append | 7.62 | 84.7% | 36.39 | 38.53 |
| post_append_warm | 7.44 | 100.0% | 39.08 | 34.54 |

## Integrity-equivalent baseline and total cost

These comparisons are not versus a serial path: the conventional projected delta arm already has the same batching, union and verified cache. Ratios below combine both seeds/all four phases per workload and cohort size; 1 = parity (lower favors ARF). Ingest totals use both initial + append requests for the matching scope/cohort and are charged once per arm.

| Consumers | Workload | ARF / conventional projected delta query CPU | ARF / conventional projected delta query bytes | ARF / conventional projected delta ingestion + query CPU |
|---:|---|---:|---:|---:|
| 1 | telemetry | 1.059 | 1.000 | 1.075 |
| 1 | compressible | 1.013 | 1.000 | 1.013 |
| 1 | high_alert | 0.986 | 1.000 | 1.040 |
| 1 | full_retrieval | 0.975 | 1.000 | 0.978 |
| 1 | small_records | 1.116 | 1.000 | 1.102 |
| 8 | telemetry | 1.003 | 0.994 | 0.993 |
| 8 | compressible | 0.961 | 1.000 | 0.986 |
| 8 | high_alert | 0.986 | 1.005 | 0.994 |
| 8 | full_retrieval | 1.011 | 1.001 | 1.009 |
| 8 | small_records | 1.056 | 0.992 | 1.059 |
| 16 | telemetry | 0.991 | 0.988 | 0.991 |
| 16 | compressible | 0.926 | 1.036 | 0.927 |
| 16 | high_alert | 1.000 | 1.002 | 1.005 |
| 16 | full_retrieval | 0.995 | 1.001 | 0.995 |
| 16 | small_records | 0.907 | 0.982 | 0.918 |

- Across 15 combined workload/cohort comparisons ARF vs equal projected delta query CPU ratios range 0.91–1.12x, total framed byte ratios 0.98–1.04x, ingest+query CPU ratios 0.92–1.10x. These are not independently replicated/CI-based claims; variable group membership and scheduling can change upstream cost. No systematic unique dominance demonstrated.
- Downstream is the dominant constraint for large individual responses. The earlier 88–96% CPU and 63–95% byte advantage was broker-to-source and pregrouped vs serial; it must not be restated as an end-to-end service gain.
- Small and compressible data may be cheaper to resend because digest hints/ref lists are larger than compressed evidence. Next research hypothesis: compact snapshot/selection identifiers, negotiation of delta vs union using actual end-to-end objective, and strong conventional conditional-cache comparator. Then measure open-loop arrival rates, overlapping updates and tail latency under overload; consented sanitized data required. Do not build distributed features or claim economic advantage.

## Evidence

- [summary.csv](summary.csv): every seed/workload/level/phase/arm aggregate. [environment.json](environment.json) records seed, process and measurement boundary. [tests.txt](tests.txt) full tests.
- Full per-wave and ingest evidence as inspectable CSV with exact integer nanosecond/byte counters and individual consumer elapsed times (JSON numeric array within CSV); no raw evidence or credentials. Each row was checked against source JSON. The benchmark commands reproduce the JSON; we preserve the measurement values in CSV rather than upload opaque archives.
- [Research protocol](../../../docs/FRESHNESS_LIVE_BROKER_PROTOCOL_2026-12-17.md).

| File | Measurement rows | SHA-256 |
|---|---:|---|
| [seed2026.telemetry.waves.csv](seed2026.telemetry.waves.csv) | 120 | `e47c2b45a35acfbb9d6d5e23b15823e61f531ecd29f3ec028d3f83be3c830bac` |
| [seed2026.telemetry.ingest.csv](seed2026.telemetry.ingest.csv) | 60 | `71668b90b7ab5ba19bee1519711a42e661ad3d07f48176b11e74473ac73c60f1` |
| [seed2026.compressible.waves.csv](seed2026.compressible.waves.csv) | 120 | `ffdc60d99114fb729754d37eafd6dc11f726e8f3fab6c4d8532ba2e4b77089ae` |
| [seed2026.compressible.ingest.csv](seed2026.compressible.ingest.csv) | 60 | `93ed3d6a756824a08b9f9e42a2b8564e17bc2ac08637687dbede3a2a448c4757` |
| [seed2026.high_alert.waves.csv](seed2026.high_alert.waves.csv) | 120 | `0e77c8b23d87c7c160ac18d7c10ba8ac28bc1bb1ddc55616fbefb68c901398d6` |
| [seed2026.high_alert.ingest.csv](seed2026.high_alert.ingest.csv) | 60 | `a13abbc28c293de9cb6f0a11a4a06b2c1a067afd97cbae0015b41d47c57d8da0` |
| [seed2026.full_retrieval.waves.csv](seed2026.full_retrieval.waves.csv) | 120 | `f5e7ea00be0267f284d744dedac588d97fe0e86520841cddf786842736143aa0` |
| [seed2026.full_retrieval.ingest.csv](seed2026.full_retrieval.ingest.csv) | 60 | `027844d795170488eceeed314a3c1054c6bf97f8dd122fae3ded4c3e43f39f6c` |
| [seed2026.small_records.waves.csv](seed2026.small_records.waves.csv) | 120 | `29f7f2491d63540c8ae7c35768095d23f50f6879bc04f58ca2137dba3d0bab82` |
| [seed2026.small_records.ingest.csv](seed2026.small_records.ingest.csv) | 60 | `27dbcbe2f25b5eb7a7680a5ac7520563a8c6a7f66ebbc81b2663db8e4e75f299` |
| [seed2027.telemetry.waves.csv](seed2027.telemetry.waves.csv) | 120 | `ee558635a704179c6ff0f239a7d7799b76a386fc0c14a0adda3817bbc827f797` |
| [seed2027.telemetry.ingest.csv](seed2027.telemetry.ingest.csv) | 60 | `b77beaa28128be69d9c125795c2a1c008dc858a2be4b65ed5a98376fc663b37e` |
| [seed2027.compressible.waves.csv](seed2027.compressible.waves.csv) | 120 | `71f94de0f050d109310ee2af95d9b278d7042de26691d1e05d8d99321bc844c4` |
| [seed2027.compressible.ingest.csv](seed2027.compressible.ingest.csv) | 60 | `d9b2150a0a4b348d1fefa4637fce3516f34244a57f39ccbaa4413f3979b2c769` |
| [seed2027.high_alert.waves.csv](seed2027.high_alert.waves.csv) | 120 | `024939073ee4e444cf21fa09a28240e1390f21ae038354071712b181ab6d7df8` |
| [seed2027.high_alert.ingest.csv](seed2027.high_alert.ingest.csv) | 60 | `6c05a8b00f7b023434b820e49203122fedf16615f59493844a0e076ef8da29e2` |
| [seed2027.full_retrieval.waves.csv](seed2027.full_retrieval.waves.csv) | 120 | `38f2531935e6b1dffb1c1792112c0b28145b05a1637bebc4ed7089d3e314ca11` |
| [seed2027.full_retrieval.ingest.csv](seed2027.full_retrieval.ingest.csv) | 60 | `b3e821ddb18b144ece2600f7ca97372c8d2fc5cb8eb5ae9b242b6cc182d0701f` |
| [seed2027.small_records.waves.csv](seed2027.small_records.waves.csv) | 120 | `bdb73806d986a7ccb117daa0d2e676309efa8dc7515ad7831dd0190bdaa17df2` |
| [seed2027.small_records.ingest.csv](seed2027.small_records.ingest.csv) | 60 | `60eec14de54ff2705a7b08aa6099e64cf1e88364a5a4449fed991f718b1e7011` |
