# Shared verified snapshot — controlled research protocol

**Greg Thomas Allen / ARF-GTA.** Branch only; no product protocol or version
change. The original observation/summary fidelity contract, independent oracle
and production code remain immutable.

## Hypothesis and fair comparison

For an already authorized cohort requesting the same scope at one instant,
verify its raw evidence once within one SQLite read transaction, calculate the
exact summary once, plan each demand individually and decode the union of
selected records once. Return an ordered list of original arf/1 responses.
No shared verification is reused across transactions. This is a deliberately
small computation-reuse experiment, not persistent cache, distributed cluster,
or autonomous aggregation feature.

Initial six-arm comparison: original tuned SQL single requests, ARF projected
single-demand requests, ARF projected multi-demand batch, conventional
authenticated projected multi-demand batch, conventional raw single-demand
requests, and conventional raw multi-demand batch. Shared projected
conventional uses precisely the same storage/integrity/union sharing logic as
ARF; only route choice differs. Raw conventional uses the unchanged raw
source's SHA-256 evidence checks (not authenticated scope seals), and is given
the same grouping, union decode and batching advantage. It is a strong
non-projected source-side competitor, not equal integrity against malicious
DB rewrites. The equivalent shared conventional variants are deliberately given the same shared computation. After the initial evaluation, add three arms that use a broker-facing normalized union representation for ARF, authenticated conventional projection and raw conventional source. Each union response carries one common summary, one deduplicated set of complete records, and ordered per-consumer route/ID selections. The independent client decoder rejects duplicate/missing/unreferenced records, invalid selection order and count; reconstructs the original response for every consumer; then the unchanged oracle verifies every response. Decoder CPU and wall time are charged to the client. There is no schema change to the reconstructed observation or summary. This is a research-only broker envelope, not a public protocol. The raw expanded-response size cap also bounds reconstruction. The broker must not mutate shared decoded record objects before delivery. No downstream serialization or client fan-out cost is measured.

The exact original tuned SQL and independent oracle remain
separate from the batch implementation. Do not credit generic batching,
compression or union retrieval as an ARF-specific invention.

Synthetic fixtures: existing five workloads, 512 logical sources (eight x64
scopes) per workload; two independent fixture seeds, cohorts of 1, 4, 16 and
32. This intentionally smaller experiment varies fan-out rather than claiming
the same scale as the projection benchmark. Fixed cardinalities per consumer
but varied requested IDs; same alerts and full retrieval rules. Randomized
arm and level ordering, each level consumes a prefix of identical demand
sequence. The initial six-arm and follow-up nine-arm results are archived separately. Actual successful framed TCP bytes and caller-process plus handler
CPU; oracle measured independently. Per-cohort latency is recorded as summed
serial network request wall time or single shared-call wall time, excluding
scheduling/batch collection delay. Ingest separate; mirror cost would add
source ingestion. No downstream consumer leg, network fan-out, concurrent
arrival, idle wait, energy, dollars or production extrapolation.

## Bounded correctness and failure boundaries

One trusted local broker represents already grouped consumers. Each synthetic
consumer obtains a separately generated credential with scope prefix ACL,
distinct from the outer broker token. The broker is trusted to deliver the
corresponding response by index only to that consumer. The broker can see the
whole batch; this does NOT claim untrusted cross-tenant confidentiality,
independent administrative identities or real client-to-client fan-out.
Credentials are ephemeral per worker and not recorded. Repeated credential,
denial, malformed demand, unknown ID, failed integrity, or oversized batch
rejects the entire batch; validation precedes evidence retrieval. Max 32
demands, bounded conservative raw response estimate 12 MiB, 512 records/scope.
Full/force-direct returns full for that specific authorized demand; another
consumer does not gain access to other demanded records. There is no
cross-epoch cache or persistent shared state. Raw evidence is rehashed for
each new transaction and a query after append/restart sees the new snapshot.
Independent oracle verifies each constituent response against original
fixture including manifest, record completeness, ordering, exact types and
scope. No relaxing the previous projection integrity or snapshot rollback
limitations. The existing independent gateway/transport-only bypass is
unchanged, not extended to live fanout. A failed cohort must fail closed.

## Reproduction

```sh
python3 -m unittest discover -s tests -v
python3 -m evaluation.shared_benchmark --nodes 512 --levels 1 4 16 32 --seed 2026 --output shared-2026.json
python3 -m evaluation.shared_benchmark --nodes 512 --levels 1 4 16 32 --seed 2027 --output shared-2027.json
```

For the initial six-arm variant, use the same commands with `--expanded-only` and distinct output names. The benchmark retains the added reconstruction timing field (zero for expanded-only).

Decision: a benefit relative to serial requests demonstrates an opportunity for
shared computation but no unique ARF advantage unless it exceeds equivalently
shared conventional baselines for equivalent semantics and trust. Evaluate
ingest amortization, bytes and CPU jointly. Retain unfavorable results. A
consented sanitized real workload is still required before external claims.
The supplied routing stability design has been preserved separately as a
[corrected deferred specification](ROUTING_STABILITY_RESEARCH_SPEC_2026-12-17.md).
