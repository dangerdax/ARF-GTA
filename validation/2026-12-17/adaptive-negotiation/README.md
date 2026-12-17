# Adaptive cache negotiation — held-out results

**Greg Thomas Allen / ARF-GTA | 2026-12-17 | research branch**

Pre-registered [success/kill criteria](../../../docs/ARF_NEGOTIATION_SUCCESS_CRITERIA_2026-12-17.md), commit 964df326d04479e792d323ca2f7f11d782604ecf before calibration. Objective weights and thresholds unchanged.

## Decision gate

- Calibration seed 2025: 5,760 exact consumer results. Held-out seeds 2026/2027: 9,600 exact results across five lanes (two adaptive and three matched-state witnesses), zero independent oracle mismatches. 57/57 tests passed; forced-direct and breaker-open override, independent bypass authorization/store, source loss/integrity and union warm-cache reconstruction tested.
- 120 matched held-out ARF consumer waves, 1,920 adaptive ARF responses. Regret is noisy observed whole-wave counterfactual; source grouping/OS scheduling can vary. Not individual measured counterfactual latency.
- After held-out execution, invalid/missing-estimate handling was hardened to preserve direct override and reject invalid direct request mode. All 240 held-out valid adaptive decisions (choice, predictions, reason) replayed identically against the final policy; original measured counters were retained, not rerun or retuned. Final test suite still passed.
- Both TCP legs on shared paths and single actual direct leg; J = total measured CPU ms + framed bytes/65536. Not economic dollar weights. Baseline has same coalescing, cache, negotiation algorithm, authenticated evidence and direct options. Workload class and phase supplied by controlled trace. No fully deployed breaker/hysteresis.
- Direct service independent process/DB/key/authorization, no broker. Both copies receive committed appends at barriers. For adaptive lifecycle totals charge both stores; no distributed atomic update/failover claim. Integrity failures never retried silently. No production changes or real workload.

| Preregistered gate | Result | Pass? |
|---|---|---|
| A: >=90% within 8% of minimum observed witness J | 69.2% | FAIL |
| B: total <=1.05× and >=2 workloads <=0.95× baseline | 0.975×; 0/5 workloads | FAIL |
| C: improve harmful workload worst-seed ratio by >=15 points each | compressible 0.3 pp; small 8.4 pp | FAIL |
| D: <=15 steady-epoch flips /1000 consumer responses | 3.12 (4/1280) | PASS |
| E: predicted and actual objective for every adaptive decision | 240 decisions | PASS |

Regret >15% on 20.8% of paired consumers; kill threshold >20%. Aggregate kill threshold >=1.10× conventional. C failure is independently no-go, as is evidence conventional techniques obtain the same gains. All gates must pass; no post-holdout change.

## Decision quality by workload

Observed consumer-weighted fraction within the 8% regret band (each matched
16-consumer wave counted with its consumers): telemetry 62.5%, compressible
70.8%, high alerts 75.0%, full retrieval 79.2%, small records 58.3%. No workload
reached the 90% go threshold. Individual strategy comparisons were measured on
separate source transactions and can be perturbed by scheduler/arrival grouping.

## Actual costs by workload (combined held-out seeds)

J per consumer, reference-only witness starts from ARF policy pre-wave cache state. Conventional adaptive has same options and own evolving cache/calibration.

| Workload | ARF adaptive J | Conventional adaptive J | Reference witness J | ARF/conventional J | ARF CPU ms/consumer | Conventional CPU ms/consumer | ARF bytes/consumer | Conventional bytes/consumer |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| telemetry | 1.216 | 1.221 | 1.386 | 0.996 | 1.186 | 1.193 | 1926 | 1789 |
| compressible | 1.115 | 1.148 | 1.160 | 0.972 | 1.107 | 1.140 | 527 | 526 |
| high_alert | 3.188 | 3.210 | 3.588 | 0.993 | 2.856 | 2.878 | 21738 | 21738 |
| full_retrieval | 8.712 | 9.089 | 9.168 | 0.959 | 7.564 | 7.909 | 75235 | 77301 |
| small_records | 1.018 | 0.967 | 1.112 | 1.053 | 1.011 | 0.959 | 484 | 484 |

- Total adaptive query J ratio: 0.975x. Both source copies’ initial and append ingestion + query J ratio: 0.979x.
- ARF choices: reference 192 (10.0%), retransmit 64 (3.3%), direct 1664 (86.7%).
- Conventional choices: reference 320 (16.7%), retransmit 64 (3.3%), direct 1536 (80.0%).
- ARF median signed prediction error 3.4%, median absolute error 7.8%; actual J vs calibrated prediction.
- All cross-phase adjacent flips 28, 14.58/1000 ARF responses (steady gate separate).
- ARF and conventional pooled p95 individual wall latency: 74.41 and 47.01 ms.
- Upstream/downstream separate in wave CSVs; direct leg counted once, labeled direct_bytes. Weights illustrative; sensitivity does not change decision.

| Exploratory bytes per CPU-ms-equivalent | ARF/conventional query J ratio |
|---:|---:|
| 4096 | 0.979 |
| 65536 | 0.975 |
| 262144 | 0.975 |

## Disposition

Preregistered result: **NO-GO for the current negotiation approach as an ARF-specific advantage. Preserve the experiment without merging.**
The policy is a simple calibrated workload/phase table; even when it improves a fixed choice, conventional systems can use precisely the same policy. Do not reinterpret a benefit over weak baseline as unique economic advantage. Before another major experiment, preregister the next hypothesis: compact cache/reference negotiation that reduces negotiation bytes and avoids paying for duplicate broker/consumer work; compare against source-side conditional cache with the same fidelity. Evidence-local placement remains promising but undemonstrated. Real consented data pending.

## Evidence and reproduction

- [decision-metrics.json](decision-metrics.json), [regret.csv](regret.csv), [calibration-profile.json](calibration-profile.json), [environment.json](environment.json), [tests.txt](tests.txt). Full inspectable waveform records and per-consumer latency arrays below; checked row-for-row against original local JSON. No credentials/raw observations.
- Run python3 -m evaluation.negotiation_benchmark --seed 2025 --output neg-cal-2025.json, then --seed 2026 --calibration neg-cal-2025.json --output neg-hold-2026.json and same for seed 2027.

| Measurement file | Rows | SHA-256 |
|---|---:|---|
| [calibration.seed2025.telemetry.waves.csv](calibration.seed2025.telemetry.waves.csv) | 72 | d7bdc3f2237d214f8cd9fb3caa7f66848017f6832afe3ad868eb805bbe4f0d71 |
| [calibration.seed2025.telemetry.ingest.csv](calibration.seed2025.telemetry.ingest.csv) | 24 | 6d8c287f87f3bbd947dad3943a33b72ebb7ef40d733e723fada095f9884a1a52 |
| [calibration.seed2025.compressible.waves.csv](calibration.seed2025.compressible.waves.csv) | 72 | cde896c05b3555cfb29908194f8fe5394d97b809de6666c35d10fef00d89f1c5 |
| [calibration.seed2025.compressible.ingest.csv](calibration.seed2025.compressible.ingest.csv) | 24 | 62c9f6644f9cddcd076463f4296ef59fe9bba227c7d06c58aefe578d65dd74ec |
| [calibration.seed2025.high_alert.waves.csv](calibration.seed2025.high_alert.waves.csv) | 72 | 41962247b5c824244149c2375835e5802c309426fa4c4db1dc406527738bc668 |
| [calibration.seed2025.high_alert.ingest.csv](calibration.seed2025.high_alert.ingest.csv) | 24 | 9236126c91e6c783c43f983c71a891f218eacefaa8e998d674d2ee0dd96d3ba8 |
| [calibration.seed2025.full_retrieval.waves.csv](calibration.seed2025.full_retrieval.waves.csv) | 72 | 8781dfc31e817c1ea2d8f5eca7ea6bb262696eb1a7736514ca032004510289d8 |
| [calibration.seed2025.full_retrieval.ingest.csv](calibration.seed2025.full_retrieval.ingest.csv) | 24 | bcc346e3ba3e440c47baa5a5a1c2ec99717ef5e3f264703ba9e7376fcc60c166 |
| [calibration.seed2025.small_records.waves.csv](calibration.seed2025.small_records.waves.csv) | 72 | 0b69914ad11dcd8483ca5b5ff8d1d981f58d19c25f4d24eae6156c6e2dd38785 |
| [calibration.seed2025.small_records.ingest.csv](calibration.seed2025.small_records.ingest.csv) | 24 | da2c816ad165f445fdecf946ac3a63a22880d94bacf42d249cef1c8ee2b925e6 |
| [holdout.seed2026.telemetry.waves.csv](holdout.seed2026.telemetry.waves.csv) | 60 | eb3c0f563342b6441ea44174824b5fd2ed52597f0ca96836681988f17c309b60 |
| [holdout.seed2026.telemetry.ingest.csv](holdout.seed2026.telemetry.ingest.csv) | 28 | b182d22c70aaf4ff0de6ae4aa0321f2a3b7c071e368176b2b44f1ab359ec8391 |
| [holdout.seed2026.compressible.waves.csv](holdout.seed2026.compressible.waves.csv) | 60 | 8623bd5a59aebd375414a99c6157113c0c8fa5f55b8d82e4bd701b390adf0dc6 |
| [holdout.seed2026.compressible.ingest.csv](holdout.seed2026.compressible.ingest.csv) | 28 | 75be9e755f8a24bc5e1d21ba5ef9069a773cf2a16cbcd33f968ae632fa4855e2 |
| [holdout.seed2026.high_alert.waves.csv](holdout.seed2026.high_alert.waves.csv) | 60 | 9943d8bcfd5fb9a40f2a8587f1e9096d2727ad81047a5a7d75b0e1dd2f925046 |
| [holdout.seed2026.high_alert.ingest.csv](holdout.seed2026.high_alert.ingest.csv) | 28 | 96797646a8a95c8f06efba146aa0dbad132a62398839b1e4117bd96a4d4037d0 |
| [holdout.seed2026.full_retrieval.waves.csv](holdout.seed2026.full_retrieval.waves.csv) | 60 | 1c956e2b2a0326ba3aa9c4702859fa78f0735ad1e979bd9841e5c61551f36e32 |
| [holdout.seed2026.full_retrieval.ingest.csv](holdout.seed2026.full_retrieval.ingest.csv) | 28 | 595b640de8d8129ae2a16eba3de5294fedd62a67c4431c566fe713d318fd78d1 |
| [holdout.seed2026.small_records.waves.csv](holdout.seed2026.small_records.waves.csv) | 60 | 8b2f6ebda13e57b9153e480c1b05883e2e91b60fbc2e37374a132ac9b931b440 |
| [holdout.seed2026.small_records.ingest.csv](holdout.seed2026.small_records.ingest.csv) | 28 | b9529d07b34c6b72a8580386658894586f2033033c04bae4026be5c7ca59cb83 |
| [holdout.seed2027.telemetry.waves.csv](holdout.seed2027.telemetry.waves.csv) | 60 | 2bb52d0961c0bf793a2077f65f65db63ee4c944a2508d74ddf1395ea94aabafa |
| [holdout.seed2027.telemetry.ingest.csv](holdout.seed2027.telemetry.ingest.csv) | 28 | 7bc38126c6e12122f198111ca767c8a1763b0c11595422af6977d892546d0dab |
| [holdout.seed2027.compressible.waves.csv](holdout.seed2027.compressible.waves.csv) | 60 | 88b81d8d137e59c7cf99b2c530371110162f75de654a9e4e2e076766dc52b994 |
| [holdout.seed2027.compressible.ingest.csv](holdout.seed2027.compressible.ingest.csv) | 28 | 69a435896c6380a3a28366f6a352859003187bf7ce9514328f072d1393b65af7 |
| [holdout.seed2027.high_alert.waves.csv](holdout.seed2027.high_alert.waves.csv) | 60 | 35d33b72a46605cece8a7b308d64c2420046963b0bc2c713185fa1e647c96e88 |
| [holdout.seed2027.high_alert.ingest.csv](holdout.seed2027.high_alert.ingest.csv) | 28 | 718cd9a4bac8803c4fcc84246480559e869973afeee4c22f82d31cf5f3fc8564 |
| [holdout.seed2027.full_retrieval.waves.csv](holdout.seed2027.full_retrieval.waves.csv) | 60 | e65a171f4312feab2278b99681c0d5ac83632485f86428be4a03c797d45feefa |
| [holdout.seed2027.full_retrieval.ingest.csv](holdout.seed2027.full_retrieval.ingest.csv) | 28 | 02fd12368e21de96bd7346e4514ceb8fd04d3cf033125873c03db190d50244f0 |
| [holdout.seed2027.small_records.waves.csv](holdout.seed2027.small_records.waves.csv) | 60 | 387d20a0463da3c16567a899865b18e995380e963a5758d87b392c4cc0c8ffcc |
| [holdout.seed2027.small_records.ingest.csv](holdout.seed2027.small_records.ingest.csv) | 28 | c5785d6002f74e8d2a72f2dac2c89c46a067d16bfa7fd10d2a389cd47fb596ad |
