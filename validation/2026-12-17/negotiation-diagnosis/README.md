# Adaptive negotiation — frozen-log error diagnosis and research disposition

Greg Thomas Allen / ARF-GTA, 2026-12-17. **Post-holdout diagnosis only.**
Parent: `5678b8eadeb5e6ecb120ef792dda83db9f19ae9c`.
Original [negotiation result](../adaptive-negotiation/README.md) and
[preregistered criteria](../../../docs/ARF_NEGOTIATION_SUCCESS_CRITERIA_2026-12-17.md)
remain unchanged. No estimator, cost weight, threshold, production code,
fidelity contract, oracle, or previously measured outcome has changed.

## Findings

Calibration: 5,760 verified responses. Holdout: 9,600 across five lanes,
including 1,920 adaptive ARF responses, 120 waves of 16 consumers each.
All 15,360 verified previously, with zero mismatches. The independent oracle
was not rerun on the historical responses in this analysis. The stored
decision log is wave-level; do not represent 15,360 as independent decisions.

37/120 waves (592/1,920 consumers, 30.83%) exceed 8% regret; 25/120
(400/1,920, 20.83%) exceed 15%. These reproduce failed gate A and its kill
condition exactly. Of the 37 misses, 25 selected the same strategy as the
cheapest witness; only nine have a selected-versus-best **witness** route
gap above 8%. On all 120 waves, 26 have such a witness route gap above 8%.
This latter statistic is diagnostic, not a replacement gate. The two runs
of the same chosen route differ by a median absolute 7.44%; 57/120 differ
by more than 8% in either direction. This variation is not a pure noise
estimate: separate source instances, different arrival grouping, OS and
timing conditions, and planner CPU may all contribute. The minimum of
three one-shot measurements also favors unusually fast samples.

| Workload | Misses >8% (of 24) | Misses >15% | Same strategy as best, among misses | Misses with witness route gap >8% |
|---|---:|---:|---:|---:|
| Telemetry | 9 | 8 | 4 | 5 |
| Compressible | 7 | 6 | 2 | 3 |
| High alerts | 6 | 3 | 5 | 1 |
| Full retrieval | 5 | 2 | 5 | 0 |
| Small records | 10 | 6 | 9 | 0 |
| Total | 37 | 25 | 25 | 9 |

Seed 2026: 16/60 misses; seed 2027: 21/60. Cold: 2/20;
warm1: 8/20; warm2: 4/20; post-append: 9/20; postwarm1: 7/20;
postwarm2: 7/20.

## Where the measured prediction diverges

For each wave let A be adaptive execution, C its selected strategy's
matched witness, B the cheapest of the three matched witnesses, and P
calibrated predicted J. The two identities below hold row-by-row:

    J(A) - J(B) = [J(A) - J(C)] + [J(C) - J(B)]
    J(A) - J(B) = [P(A) - P(B)] + [(J(A)-P(A)) - (J(B)-P(B))]

The second residual can be decomposed into source handler CPU, host
(broker/client/decision) process CPU, and wire bytes / 65536. Source and
host predictions are reconstructed from the original two calibration
waves in the exact same selected profile cell; those components sum to
the original prediction exactly. The first identity separates actual
same-strategy execution variation from the observable witness route gap;
neither is a causal attribution of scheduler effects.

For the 37 misses, sums in original J units (CPU-ms-equivalents):

| Observed regret decomposition | J units |
|---|---:|
| Adaptive minus same-strategy witness | +265.810 |
| Selected-strategy witness minus best witness | +43.956 |
| **Actual total gap** | **+309.766** |

Same-strategy execution gap accounts for 85.8% of the signed total gap
within the failed-wave subset. This is a selected subset decomposition,
not an estimate of the fraction of all performance cost or a cause.

| Prediction-margin decomposition | J units |
|---|---:|
| Predicted margin (chosen minus best) | -25.955 |
| Differential source CPU residual | +247.155 |
| Differential host CPU residual | +87.050 |
| Differential wire residual | +1.517 |
| **Actual total gap** | **+309.766** |

CPU's absolute combined residual dominates wire's absolute residual in all
37 missed waves. The signed wire residual is small under the **original**
illustrative weight. It is not a claim that network cost is universally
unimportant. The measured planner time on these waves totals 0.655 ms; the
decision function itself is not the main overhead.

All 120 held-out witnesses per strategy provide a less selection-biased
diagnostic of predicted versus realized cost (aggregate actual/predicted - 1):

| Strategy | Actual J vs predicted J | Actual CPU vs predicted CPU | Actual wire vs predicted wire | Median absolute J error |
|---|---:|---:|---:|---:|
| Direct | +0.89% | +0.91% | +0.69% | 8.08% |
| Reference | -4.08% | -4.93% | +4.11% | 7.17% |
| Retransmit | -7.06% | -7.91% | +0.88% | 12.49% |

Positive means cost was underestimated. Negative means cost was overestimated.
Reference costs are slightly overestimated in aggregate but not uniformly:
telemetry +16.94%, compressible -5.16%, high alerts -12.69%,
full retrieval -3.58%, small records +2.40%. Therefore there is no single
well-supported global reference correction.

Reference chosen 12/120, best witness 18/120, only two of its 12
selections actually had reference as cheapest witness. Direct chosen
104/120, best witness 90/120; retransmit chosen 4/120, best witness 12/120.
All 12 reference selections were post-append with no pre-wave hints.
The original policy substitutes the **cold initial 56-record** calibration
for empty hints even at post-append 64-record state, confusing cache
coldness with evidence size/phase. This is an identifiable specification
defect; it is not sufficient to justify an objective-changing or
holdout-tuned patch. The 12 selected reference waves actually cost
801.147 J versus 744.012 predicted (7.68% above); direct witnesses on those
same waves cost 736.595 J. Eight of 12 show >8% witness route gap, five of
those are also in the original 37 misses. Across all 120 waves, reference's
aggregate observed J is 6,303.318, retransmit 6,534.958, direct 5,697.051,
adaptive ARF 5,855.565. Direct witness cost is 2.71% lower than actual adaptive
ARF. This is a retrospective matched-state comparison, **not** a new
end-to-end always-direct trial or a unique advantage over conventional.

Cache-state evidence: 96 reference witness waves started without hints
(1,626 observed hits / 4,183 refs, 38.9%); 24 started with hints
(1,160 / 1,160, 100%). Within-wave caching accounts for hits even with no
pre-wave hints, so binary hint presence masks the actual overlap and
batch composition. The negotiator does not separately predict hit
probability or measure the CPU of reconstruction; the host aggregate
includes broker scheduling, framing, cache work, reconstruction, TCP
client cost and decision calculation. Source grouping also changes
realized call count. Do not invent a causal hit or reconstruction error
from aggregate logs. These are instrumentation requirements for future work.

## Decision: Option B — simplify research posture, then pivot the lever

Reject another policy tuning cycle on this holdout. There is a fixable
phase/cache-state confound, but substantial same-strategy variation,
workload-specific error, and near parity against an equally capable
conventional system remain. Even a better route estimator can be used by
the conventional comparator. The previous economic no-go remains intact.

Keep the independent direct path as the default research control; retain
reference/union only as controlled optional comparisons. This is a research
recommendation, **not** a change to deployed policy or product version.
Preserve all old logs and failed gates. Before a new experiment, freeze a
new research question and fresh seeds: source/evidence-local computation
placement with exact authenticated evidence, freshness, and strong source-local
conventional replacement. Test whether eliminating extra transport, mirrored
evidence and broker reconstruction yields durable improvement; equip the
conventional baseline with identical integrity/index/cache/coalescing
opportunities. Measure sustained and burst workloads, duplicate-store
ingestion, end-to-end bytes, source/client CPU, source-side verification and
reconstruction separately, memory, tails and repeated same-strategy variance.
No weaker freshness or fidelity, no security shortcuts. Independent oracle,
failure cases, existing direct bypass and no-go publication stay mandatory.
Calibrate/hold out independently and predeclare comparisons, repeated-run
method, economic objective and kill thresholds before new outcomes. No
real-world validation until consented sanitized data arrives.

## Reproducibility

From repository root:

    python3 -m evaluation.negotiation_diagnosis --output /tmp/arf-negotiation-diagnosis
    python3 -m unittest discover -s tests -v

[diagnosis.json](diagnosis.json) includes all inputs' SHA-256,
grouped error statistics, count reconciliation and diagnostics.
[wave-decomposition.csv](wave-decomposition.csv) includes all 120 paired
waves, original choice, best observed witness, both decomposition identities,
predictions, cache counts and source calls.
Witness prediction residuals for all 360 strategy-waves are split into
[direct](witness-predictions.direct.csv),
[reference](witness-predictions.reference.csv) and
[retransmit](witness-predictions.retransmit.csv) CSVs.
The script independently reconciles the stored per-wave regret, verifies
calibration component sums against the profile and verifies each objective
against recorded CPU and bytes. Tests cover consistency and corrupt
objective rejection. Original oracle response assertions were run in the
previous evaluation; no additional performance samples were collected.
