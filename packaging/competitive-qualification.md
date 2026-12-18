# ARF competitive qualification protocol

Status: proposed acceptance protocol; no performance claims or production approval.

## Baselines
Compare exact same payloads, endpoints, transport security, hardware and network conditions against direct HTTPS, gzip/zstd transfer, and content-addressed deduplication where applicable. Report baseline configuration and tuning. Include cold and warm caches, incompressible payloads, small records, changing content, and mixed workloads.

## Measurement
Record wire bytes including control traffic, elapsed time, p50/p95/p99 latency, CPU seconds, peak memory, storage overhead, cache state, reconstruction digest, and failures. Randomize paired trial order, retain raw samples, publish confidence intervals and report regressions as well as gains. Never equate reduced wire bytes with reduced AI inference cost without measuring inference.

## Adaptive policy
Direct transfer is the safe fallback. Candidate policies first operate in shadow mode; no exploration on unauthorized requests or sensitive data. Bound exploration budget, CPU, memory, retries and policy update rate. Use independent held-out traces and distribution shifts. Compare realized cost with direct baseline and offline oracle; report regret, tail latency and fallback rate. Policy changes cannot modify authorization, witness checks, integrity or resource ceilings.

## Proposed release gates
- Zero incorrect reconstruction or unauthorized acceptance in all qualification trials.
- Zero unresolved HIGH/CRITICAL findings under existing scanner policy.
- Demonstrate statistically supported gains on explicitly identified target workloads, and disclose workloads where direct transfer wins.
- Proposed noninferiority margin: no more than 5% p95 latency regression on direct-fallback workloads, subject to paired confidence interval.
- Multi-host independent network tests, packet loss, latency shifts, partitions, restart and journal rollback.
- At least 24 hours sustained mixed load with bounded resource usage and no security invariant failures.
- Retain exact image digest, SBOM, workload seeds, raw measurements and environment configuration.

Do not claim universal superiority. Do not merge or authorize deployment on this protocol alone.
