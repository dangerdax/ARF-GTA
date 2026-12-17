# Adaptive cache negotiation — pre-registered success and kill criteria

**Greg Thomas Allen / ARF-GTA.** Frozen before calibration or evaluation.
Research only. Main, product version, original fidelity contract and independent
oracle unchanged. Thresholds and primary objective cannot be changed after
results. This operationalizes the supplied proposal, including its stringent
advantage/kill conditions. No production-grade breaker or hysteresis claim.

## Strategies and comparison

REFERENCE = source verified delta and broker cache reconstruction.
RETRANSMIT = source verified lossless union and broker reconstruction; broker
also seeds its bounded cache from freshly received canonical records so that
future reference is possible (charged). REFERENCE never bypasses source
rehashing and authenticated projection/seal checks. A missing/corrupt ref,
authorization, transport or verification failure fails closed; no silent retry.
DIRECT = consumer connects to separate conventional authenticated projected
source (separate process, DB, key, consumer credential and listener), no
ARF broker/coalescing, with exact tuned selection or explicit full request.
Both adaptive systems have access to that same class of direct path. Forced
direct / breaker-open policy overrides cost before any relay request, for
subsequent explicitly selected direct requests; integrity failures are not
masked by same-request fallback. Full retrieval remains exact in either
representation; an explicit forced-direct request bypasses the broker.

Conventional comparator receives identical authenticated projection, union,
cache, consumer authorization, calibrated negotiation algorithm and options.
Candidate ARF and conventional shared source differ only in existing
selection/routing behavior. Both use separate source instances, not a weak
serial-only comparison. No ARF-specific advantage is presumed.

## Execution plan

One prior calibration seed 2025, 128 logical sources / two 64-record scopes per
workload, five workload classes, 16 consumers per simultaneous controlled wave,
2 ms broker collection window. Cold 56 records, two same-epoch warm waves,
append remaining 8 and then two same-epoch warm waves. Calibration measures
all three strategies for each source variant and workload/phase; costs are
averages of CPU and framed bytes per verified consumer. The explicit policy
selects minimum estimated objective for declared workload class and phase,
using the cold calibration reference estimate instead of a warm estimate
when no cache hints are present. This is a deliberately simple small
calibrated cost table, not online learned weights; no held-out data, oracle,
future outcomes or counterfactual measurements used by either policy.
Workload class and phase are supplied by controlled trace/ingest barrier,
not inferred from real traffic. Freshness still proven by current source.
No extra hysteresis implemented; measure steady-state transitions first.

Held-out seeds 2026 and 2027, same workload family and phase sequence. For
each wave, time the adaptive ARF and equally adaptive conventional paths,
plus ARF reference/retransmit/direct witnesses on same authorized demand and
committed snapshot. Copy adaptive ARF broker's immutable pre-wave cache map
into the two witness brokers before timing: this matches feasible reference
state rather than giving witnesses future evidence; no cross-scope copies,
cache snapshots and witness instrumentation are outside measured policy
cost. Both adaptive arms retain independent history. Witnesses are separate
processes; independent source data written identically at barriers, queries
may group differently due OS scheduling. Randomize arm order. Regret can be
estimated only at whole-wave level; assign the wave's regret to its consumers
for a consumer-weighted statistic, not claim exact individual counterfactuals.
Fixed reference witness is a matched-state reference-only control, not a
separately evolving always-reference policy. Earlier results stay unchanged.

## Primary economic objective (fixed before execution)

J = total CPU milliseconds + total successful framed application bytes / 65536.
This explicitly illustrative weight treats 64 KiB of transmitted framed data
as one CPU-ms-equivalent; not monetary cost, energy, measured network prices
or latency. Query J includes client/broker process CPU measured once per
wave + source handler CPU, both TCP legs (direct is its single actual leg),
request/response and reconstruction and policy computation. Oracle excluded.
Record ingestion separately: both adaptive systems provision both source
stores with both initial and append writes, charged in total lifecycle J
sensitivity; witness arm provision costs separately reported, not charged to
adaptive paths. Primary decision quality/query comparison uses query J,
secondary separate CPU, bytes, p95 consumer latency, lifecycle J, predictions,
actual executed J, strategy distribution, flips; exploratory sensitivity
bytes/4096 and bytes/262144, not used to decide success.

## Mandatory and GO (all are required)

- Zero independent oracle mismatches, all tests green (at least previous 54),
  exact current authorized snapshot, fail-closed integrity/corruption and
  unavailable source, forced-direct and breaker-open decision override tests.
- A: >=90% consumer-weighted held-out waves have regret chosen J / minimum
  observed witness J - 1 <=8%; separate fraction >15%; compare workload
  means for systematic domination. These are noisy matched-state counterfactual
  measurements, not true independent individual regret.
- B: total held-out query J <=1.05x integrity-equivalent adaptive conventional,
  and at least two of five workload totals <=0.95x. Compare same seeds/waves.
- C: for compressible and small-record workloads individually, worst
  seed-level query J ratio vs conventional adaptive improves by >=0.15
  absolute (15 percentage points) from same-wave reference-only witness ratio
  to adaptive ARF ratio. Historical previous run had no fixed objective or
  equal trace; contemporaneous control is predeclared substitute.
- D: <=15 strategy transitions per 1000 consumer responses in adjacent
  unchanged-epoch warm wave pairs (warm1->warm2, postwarm1->postwarm2);
  explicitly report also all cross-phase changes. If higher, document cost
  reduction; no smoothing to hide changes.
- E: every adaptive decision logs estimates for each strategy, chosen,
  reason, cache-hint count, and actual observed query J, bytes, CPU, latency.
  Direct overrides never require reference to cached records.

## NO-GO / pivot (any is sufficient)

Any correctness/integrity/freshness failure; overall query J >=1.10x baseline;
consumer-weighted regret >15% on >20% of held-out responses; C fails;
or improvements are achievable by equally capable ordinary conventional
techniques. Do not claim success simply because ARF beats its own fixed
reference path. If gate fails, report the actual negative result; no retuning
after holdout. Proceed only with a new predeclared research question.

## Limitations

Loopback controlled burst cohorts, barrier commits, not open-loop WAN/sustained
load. Authorized synthetic data only. Cache hits verify source raw evidence
each time. Whole valid DB rollback still undetectable in isolation; oracle
detects stale relative to independent fixture. Direct copies maintained by
the independent experimental harness at commit barriers, not distributed
transaction/production failover. No inherent economic or production claim.
