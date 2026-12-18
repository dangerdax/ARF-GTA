# Adaptive Relay Fabric a14 — bounded recursive stage-cost digital twin

Research only, 2026-12-18. Base draft #6 a13 d605f2a532635c1b4935e3064bba4cb8673e945e; a13 GitHub CI run 50309203170 succeeded. Legacy package/CLI identifiers unchanged. The twin does not influence client choices and is not a network topology twin or an in-flight controller.

## New engineering

- Opt-in per-stage nanosecond timing in successfully verified client results: initialization/manifest, planning, execution, final verification, installation, advisory bookkeeping. Stages sum exactly to the reported interval; cleanup and benchmark IPC excluded. No identifiers/secrets, no traces on existing artifact fast return, no success trace on exceptions. Route-level fallback, retry and legacy noncandidate results are not eligible for training.
- In-memory, single pending decision, bounded LRU state, independent context/adjacent-power-of-two size scope. Recursive exponential log residual updates to nominal execution costs, empirical lower/upper envelopes and shared auto overhead learned only from actual auto outcomes. Large shocks reset confidence and discard unobserved alternate route predictions in the affected scope. Strict nominal-wire cap (not a guarantee of actual bytes), stale/insufficient-evidence abstention; no speculative probes. Verified feedback is a caller assertion, and only the actually authorized route is accepted even if another is recommended.
- This is a small adaptive mathematical estimator, not an LLM and not demonstrably new in the scientific literature. No production route authority or self-modifying code.

## Controlled reversal stress

100 seeds, 12,000 scored cases, actual authorized full-delivery feedback only and controlled initial calibration on both simulated arms. 100 simulated reversals at step 40; all 100 first shocked recommendations are harmful, then all abstain for the next 39 decisions. Stable phase: 4,000/4,000 lower-wire beneficial recommendations; aggregate 479.78 vs 3279.14 simulated seconds. Reversal phase: 100/4000 harmful, 336.52 vs 239.86 simulated seconds due to first-shock losses. Recovery phase: no recommendations because alternate outcomes remain unknown. Across all phases 200 observed drift resets, 100 harmful recommendations. This exposes the latency/knowledge tradeoff: faster quarantine, but loss of opportunity until independent alternate evidence arrives. Simulation is not measured performance.

## Measured stage evidence and held-out replay

Actual signed TLS loopback, distinct client and origin processes, independent cmp, same signed root policy and ACL; 486 exact trial artifacts and 15 exact warm seeds. Three synthetic development families; real ARF ZIP/TAR formats of **one** held-out release pair. Three profiles, three rounds; app pacing rather than physical WAN. Full traces preserved in split data. Archive pair repeated from a13 so not an independent new product family. New synthetic seed 96213. Trace timings excluded from each decision until after the outcome; no counterfactual outcome used to update held-out model. Controlled dev calibration rows 198; baseline auto-only feedback in holdout for both a13 and a14. Match forced arms only for offline scoring; their planner overhead differs from an actual override.

| Policy | Held-out paired groups | Recommendations | Harm >10% | Total measured counterfactual time | HTTP body |
|---|---:|---:|---:|---:|---:|
| Static | 18 | 0 | 0 | 1.339 s | 4.675 MB |
| a13 risk | 18 | 7 | 6 | 1.549 s | 7.504 MB |
| a14 twin | 18 | 0 | 0 | 1.339 s | 4.675 MB |

a14 avoided all six harmful a13 recommendations, but **did not improve the static baseline**: 17 abstentions for insufficient fresh evidence and one no-safe-advantage; 0 useful recommendations. Static/a14 P95 regret 91.5%, median 1.43%; a13 risk 225.65% and 20.85%. No promotion. The 18-group repeated corpus is small and not independent customer evidence; a zero-recommendation outcome cannot establish advantage. Models froze before replay.

A measured diagnostic: fast-known ZIP auto median init/manifest 14.85 ms vs execution 4.63 ms, planning 0.38 ms. TAR fast-known auto median init/manifest 15.57 ms, execution 18.08 ms, final verification 6.85 ms. Medians independently computed, not required to sum to median total. This supports targeting session/manifest setup and verified installation costs as well as route choice. No new connection pooling or optimization shipped.

Repro: `PYTHONPATH=. python validation/a14/replay_twin.py --input validation/a14/trace-data --output /tmp/a14-replay.json`; `PYTHONPATH=. python validation/a14/stress.py`; exact JSON replay equals combined trace replay. Full combined trace, raw simulated rows and wheel in dedicated evidence checkpoint if saved. No benchmark-derived model deployed.

## Next gates

Collect independently varied real release pairs (including tiny archives and small/large changes), target per-origin session setup and signature/manifest overhead under repeat transfers, verify CPU/network timing with controlled profiles, evaluate safe bounded reacquisition of alternate evidence without byte or latency regressions. Keep fast direct fallback and signed digest/monotonic acceptance authority. No live activation before actual WAN/customer A/B, independent security audit and dependency hash locks. Prior physical 10/50 GiB, Windows, audit and commercial readiness gates remain open.

## Qualification and package

185/185 fresh regression tests passed (98.297s, Linux CPython 3.12), including six targeted twin invariants and verified opt-in timing assertions. Corrupted compressed transfer and interruption remain fail-closed with trace enabled; existing-artifact return exposes no trial trace. Linux CPython 3.12 a14 wheel built; allowed scope and RECORD verified; fresh installed CLI smoke passed compressed/reference/segmented/window exact delivery, corrupt-local-window raw recovery, ACL, root authorization and old-key rollback denial. Scoped CycloneDX SBOM and checksums regenerated; version pins are not hashes. a14 remote CI pending until GitHub runs.
