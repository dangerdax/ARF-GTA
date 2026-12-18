# Adaptive Relay Fabric — a13 component-aware shadow recovery
Date 2026-12-18. Base: public draft #5 a12 commit cbef95160c3008b1558c8e0482ee000bb5897feb; a12 remote CI workflow #4 passed. Brand, package and protocol identifiers remain compatible. No live override, no commercial release claim.

## Implemented
- Route-shared normalized component regression: wire, per-request latency and local CPU/rebuild/decode. Ridge-stabilized three-feature online regression and scalar prior, exponential forgetting, two-direction residual change response, bounded coefficients, bounded route state. Model parameters are empirical corrections, not uniquely identified physical rates or statistical coverage.
- Separate risk-sensitive variant: 5% near-optimal predicted-cost slack for incremental traffic minimization, tighter predicted probe risk ceiling. Original a13 component model and a12 retained.
- Partial feedback only: one decision, one verified caller-asserted outcome from authorized or simulated recommended route; strict identity and validation; capped cumulative extra traffic and probe counts. No client calls the model.
- Explicit opt-in advisory route feature snapshot on successful verified client completion. No content, digest, credentials, paths or write authority in snapshot. Benchmark workers opt in; ordinary calls unchanged.
- Engineering a13 version and installed wheel qualification. Preregistered protocol, independent seed holdouts, full raw evidence, actual TLS matched trials and trace replay.

## Synthetic experiments
Development seeds 82000–82004; first untouched holdout 83100–83119; risk variant independent holdout 85100–85119. Six scenarios, 800 steps, 200 warm-up, 72,000 holdout cases per policy. 450,000 raw policy-case rows across four runs (including development). Simulator-only counterfactual outcomes used for scoring, selected route observation only for training. No real network or independent validation claim.

First holdout: component variant P95 <=10% in all six scenarios; harmful count 590 -> 305 (48.3% reduction). Fresh matched risk holdout:

| Scenario | a12 P95 | a13-risk P95 | a12 harmful | a13-risk harmful | a12 extra/raw | a13-risk extra/raw |
|---|---:|---:|---:|---:|---:|---:|
| stable | 1.0% | 0.0% | 52 | 14 | 0.2% | 0.0% |
| reference-shift | 35.3% | 0.0% | 28 | 22 | 5.9% | 9.8% |
| cpu-shift | 12.0% | 7.1% | 40 | 23 | 0.6% | 1.6% |
| network-shift | 0.0% | 0.0% | 38 | 26 | 0.1% | 0.0% |
| mixed-cache | 9.3% | 0.0% | 48 | 20 | 0.6% | 2.3% |
| transient | 52.7% | 0.0% | 415 | 40 | 4.6% | 5.0% |

621 -> 145 harmful recommendations (76.7% lower); all six latency P95 gates pass, all medians zero. Four per-scenario extra-traffic gates fail. The oracle traffic-floor analysis on first holdout suggests the joint P95/extra traffic gate is theoretically feasible with perfect information, not a guarantee of online feasibility; it explains why a13 must not be promoted. No route overrides.

## Actual measured qualification, not synthetic
Signed HTTPS across separate Linux processes, independent cmp per trial, same base/pin/ACL; application-paced loopback, not WAN. 216 exact real ZIP/TAR release-pair transfers plus 486 exact transfers in second opt-in measured trace suite, 21 additional verified warm seeds. Some tooling and computations ran concurrently; elapsed comparisons are noisy, not universal superiority evidence. First real pair suite at paced 80 Mbps/40 ms: ZIP 0.618x median time / 0.046x HTTP body vs fastest forced conventional; TAR 0.775x / 0.048x. Fast known-loopback TAR 1.714x wall time, despite lower bytes. Second real pair suite likewise has fast-link failures. See measured scorecard and raw observations.
 
45-group actual measured trace replay with a13-risk is a **failed gate**: static P95 106.6% / median 8.9%; a13-risk P95 143.0% / median 21.9%. Total measured paired replay time 4.417s vs 4.308s (+2.5%), body bytes 20.67 MB vs 5.27 MB (~3.92x), six harmful recommendations. The forced alternate has different planning overhead and repeated trials, so this is exploratory counterfactual replay, not execution. Current simulator omitted important fixed and per-route costs; real trace generalization is insufficient. Live baseline stays unchanged; do not promote even though simulator passes.
 
Reproduction: run PYTHONPATH=. python validation/a13/replay.py --input validation/a13/trace-data --output /tmp/replay.json. Split trace data retains all original JSON values and produces byte-identical replay JSON. Full combined trace and four raw simulation CSVs are in the separately saved checkpoint; repo contains lossless split measured trace, real release trials, per-run summaries, hashes and reproduction scripts. Fixture hashes recorded, fixtures are prior actual release archives, not bundled third-party payloads.

## Commercial status
Engineering alpha only. P0: independent security audit, hash-locked dependencies, actual measured policy qualification, reconcile or explicitly retire missing a10; remote a13 CI. P1: measured fixed-overhead and route costs, realistic WAN/edge, 10/50 GiB physical TLS delivery, external open-source comparators, concurrency, economic and bandwidth tradeoffs. P2: Windows, SDK, deployment and operational support, rights/IP review, paid/customer pilots. No a13 live route authority or novelty claim.

## Logical capacity and fresh package qualification
- Logical 1 GiB smoke and 10 GiB capacity (2,560 unique 4 MiB windows, eight actual reference patches, one corrupted local copy forcing a raw fallback) both PASS: actual production window decoder, per-window digest, signed segment layout projection, independent aggregate SHA-256. For 10 GiB, virtual range-body bytes 4,328,672, nine virtual range requests, 106,236 KiB peak RSS including the harness, 160 batches. Source and destination virtual; no physical 10 GiB disk installation, real TLS, ACL or durability. Timing is algorithm/harness wall time, not end-to-end. Physical 10/50 GiB still open due 18 GiB available disk vs >50 GiB working space required.
- Full fresh regression 179/179 in 79.957 seconds, CPython 3.12 on Linux; new targeted 9/9 component tests, opt-in trace test among 19/19 adaptive codec tests. 
- a13 Linux CPython 3.12 wheel built, wheel scope and RECORD hashes checked, fresh venv installed CLI smoke passed signed compressed/reference/segmented/window exact reconstruction, fallback, ACL, and old-key rollback denial. Scoped SBOM and checksums generated. Dependency version lock not a hash lock.
