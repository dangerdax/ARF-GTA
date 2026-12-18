# Adaptive Relay Fabric — a12 shadow recovery checkpoint
Date: 2026-12-18. Product brand: Adaptive Relay Fabric (ARF). Legacy package, command, protocol and repository names are deliberately unchanged for compatibility.

## Provenance and consolidation
Local historical a7 commit 7480d343b45cb77cce50587b19847616951efdba (all 286 tracked blob SHAs and modes match public a11 ancestry). Recovered original a8 working history through e6f706f and original a9 work-in-progress on f039c78, including raw verified-window benchmark outputs and source, from the earlier engineering workspace. a11 restored from the saved exact checkpoint and simulation archive. The independent a10 implementation is still missing and must not be represented as recovered.

## Recovered a9 evidence (historical, not freshly re-run)
Run python validation/2026-12-18/fusion-verified-window/summarize.py. Matched: 270 exact artifacts, 6/9 auto gates, 4/6 forced a9/a8 matched gates. Independent historical holdout: 54 exact, 2/3 auto gates, 3/3 forced matched gates. Decoder median CPU savings by case 24.9–33.7%; unrelated-compressible publisher median paired CPU reduction 75.6%, but shifted-mixed and related-compressible publisher CPU worsened. Evidence does not support universal superiority.

## a12 implementation
Route-specific context residual estimates, exponentially weighted variance, two-sided cumulative change detection, stale-route uncertainty, and bounded simulated probes. Separate cost and traffic risk: cumulative recommendation extra wire <= 35% of cumulative raw bytes (default); individual route <= max(raw size, authorized wire). One pending decision, only feedback for authorized or recommended route; successful verified observation required; capped model memory; deterministic tie breaking. The actual client remains unchanged: no route override or autonomous exploration. A 'verified' flag is a caller assertion, not a cryptographic proof; real integration must source it at trusted completion. No statistical coverage guarantee; no persistence or concurrency guarantee. No new runtime dependency.

## Synthetic experiment
Reproduce: PYTHONPATH=. python validation/a12/simulate.py --start 71000 --seeds 20 --steps 800 --output /tmp/arf-a12-replay
Six scenarios, 20 seeds each, 800 chronological decisions per seed, first 200 warm-up. 72,000 scored cases per policy, 216,000 policy-case rows; independent learner states, only simulated executed route observed after decision. Oracle costs computed from hidden environment parameters for evaluation only. Actual measures are simulated cost-model seconds, not measured network timings or exact reconstruction. Static and a11 use same baseline (nominal select, not entire client guards). All recommendations remain shadow; only simulator branches execute hypothetical choices. Raw CSV retained in full checkpoint; deterministic summary and script in Git. Initial evaluation not an independent external holdout or claim of generalization.

| Scenario | a11 P95 regret | a12 P95 regret | a12 >10% worse than baseline |
|---|---:|---:|---:|
| Stable | 11.4% | 1.6% | 53 |
| Reference shift | 126.5% | 35.7% | 31 |
| CPU shift | 15.8% | 13.8% | 54 |
| Network shift | 118.1% | 0.0% | 40 |
| Mixed cache | 15.3% | 10.2% | 61 |
| Transient | 84.9% | 53.3% | 452 |

P95 target <=10% fails four scenarios; all six median regrets are zero. The reference-shift total hypothetical elapsed cost falls 4.6% but wire rises 66.1% vs a11 (6.5% of raw bytes extra); transient cost falls 2.1% but wire rises 48.8% (4.9% extra/raw). 691 harmful recommendations across 72,000 a12 scored cases; none are live overrides. Do not promote. Next: shorten recovery detection/revisit delay without exploratory regressions and evaluate with measured trace replay; freeze targets before further tuning.

## Commercial qualification
P0: complete a10 provenance or explicitly retire it; full CI; actual dependency hash locks and reproducible release wheels, signed delivery and independent security review. P1: improve fast-link gates, externally benchmark actual release pairs, verify 10/50 GiB and realistic WAN, concurrency and cost economics; operational telemetry and offline trace evaluation. P2: Windows support, documented API and integration, licensing review, controlled consented customer pilot and support process. Engineering alpha only. No claim of production readiness.

## Fresh a12 local qualification
- CPython 3.12.16 Linux: 169/169 unittest tests passed in 87.495 seconds (recovered a9, a11 and a12 tests).
- New engineering wheel 0.1.0a12 built using the existing package name, native extension and exact installed build dependency versions. Wheel RECORD hashes and scope passed. Installed into a fresh venv; compiler-free CLI smoke passed exact, signed compressed/reference/segmented/window reconstruction, fallback, ACL and rollback denial.
- Generated scoped CycloneDX SBOM and checksums, included in package evidence. Dependency versions are pinned but not hash-locked. No Windows or remote CI result claimed.
