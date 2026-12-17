# ARF consolidated engineering roadmap

Current imported release: v0.3.0. All planned versions beyond that are proposed, not released. Original roadmap: [docs/ROADMAP.md](docs/ROADMAP.md).

## Baselines

- v0.2.0: immutable original archive, preserved Git commit and 13 reproduced tests.
- v0.3.0: unchanged imported release code with 22 reproduced tests, fresh wire benchmark and review limitations.

## Proof-first gate (no feature or version bump)

[Core proof experiment 1](validation/2026-12-17/core-proof/README.md): independent oracle, separate tuned baseline, bypass/failure tests, 32 tests passed and 5,760 verified measured queries across two synthetic seeds. The tuned direct source matched bytes and consumed less measured CPU on all five workloads. This is a **failed economic proof gate**, not a commercial win. Hold v0.3.0 fixed until causes are measured. A consented, sanitized offline shadow replay is pending user dataset.

## Deferred work — v0.4 evaluation kit

1. Define independent baseline oracle and explicit fidelity contract. Verify full output and required records, not shared summary-object equality.
2. Instrument CPU, p50/p95/p99 latency, memory, actual bytes/retries and end-to-end task cost; price weights must have documented units. Test against tuned external baseline.
3. Implement independent gateway/client bypass and crash/state-retention tests.
4. Package consented, sanitized real telemetry workload replay/shadow sidecar. Keep prototype output away from live decisions.
5. Establish CI using Python/Node and reproducible benchmark reporting; test schema migration and capability worker contracts.

## Later gates

- v0.5 single-site pilot: approved workload, no exactness regression, meaningful net costs vs tuned baseline, TLS/tenant isolation/least privilege, auditable decisions and independent security review.
- v0.6+ distributed and AI research: tested partition/replica durability, bounded backpressure and real process/host experiments; only then evaluate measured model-token and hardware offload benefits.
- Commercial release: documented paid-customer value, reliable support/operations and evidence-led product claims.

Design invariants: retain required raw evidence, unknown remains unknown, exact deterministic transforms, authorized scopes, provenance, reversible direct path and fail-closed integrity/access checks.
