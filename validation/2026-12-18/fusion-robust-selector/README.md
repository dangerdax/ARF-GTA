# ARF-GTA Fusion v0.1.0a5 — robust selector and independent reference-delta investigation
**Greg Allen | Quasar Technology & Clean Energy Services Inc. | 2026-12-18**

**Private engineering alpha — no public or paid release.** Guarded learning is opt-in; no claim of universal or commercial superiority.

## Delivered

- Guarded learned selector: like-for-like authenticated manifest phase comparison, configured fallback when a discontinuity is detected, multiscenario cost/byte caps on indexed updates, no dedicated measurement probes. 4x rate jumps replace stale values; an incomplete profile reset removes obsolete network values.
- Disabled/too-small-cache fast path: eliminate unnecessary filesystem lookups and redundant cache hashes without skipping required chunk and final artifact verification; advisory inventory/profile persistence combined in one post-commit transaction.
- **121/121 final regression tests passed** (v4: 115). An earlier 121-test run failed the live-delay integration case: a fixed 120 ms perturbation was insufficient to guarantee the unchanged 3x/30 ms discontinuity threshold against a slow TLS baseline. The test now injects a delay based on its actual measured baseline, exceeding the same threshold. Failure output is preserved; no production criterion was weakened.
- **324/324 exact matched HTTPS outputs and 17/17 prior training downloads**, independently compared; 341 total exact network-transfer outputs. Separate-process TLS, application-write pacing and injected request delay, not actual WAN or kernel packet-loss shaping.
- Linux x86_64 CPython 3.12 wheel verified and installed with compiler-free CLI smoke, exact update, root-signer rotation and rollback denial. Release/2 formats unchanged.
- Separate independent Zstd CLI patches (8/8 exact) and small bounded signed reference-patch research prototype (4/4 exact, 32/32 negative cases denied). Not integrated into the release wire layer or wheel.

## Transition failure contained

Final code confirmation ran selector-only after the development full-mode transition trial. Both are retained; the latter started near the completion of advisory-transaction changes, so the confirmation is the final-revision selector evidence. Steady/holdout trials began after implementation changes. All use the same current engine for old unguarded policy, static and guarded arms, not separately installed old binaries.

| Test | Profile | Static ms | v4-style learning ms | Guarded ms | Guarded/static | Old/static | Guarded/static body |
|---|---|---:|---:|---:|---:|---:|---:|
| Full-mode development | changed-fast-to-paced-25Mbps-60ms | 380.7 | 1521.3 | 405.0 | 1.064x | 3.996x | 1.000x |
| Full-mode development | changed-bandwidth-only-25Mbps | 294.4 | 782.7 | 289.5 | 0.984x | 2.659x | 1.000x |
| Full-mode development | changed-paced-to-fast | 92.5 | 94.2 | 84.2 | 0.911x | 1.019x | 1.000x |
| Final confirmation | changed-fast-to-paced-25Mbps-60ms | 376.2 | 1571.7 | 402.9 | 1.071x | 4.178x | 1.000x |
| Final confirmation | changed-bandwidth-only-25Mbps | 302.1 | 766.9 | 327.7 | 1.085x | 2.539x | 1.000x |
| Final confirmation | changed-paced-to-fast | 139.6 | 79.8 | 93.4 | 0.669x | 0.572x | 1.000x |
| Independent-seed holdout | changed-fast-to-paced-25Mbps-60ms | 644.9 | 2195.5 | 668.1 | 1.036x | 3.404x | 1.000x |
| Independent-seed holdout | changed-bandwidth-only-25Mbps | 547.9 | 2114.7 | 532.6 | 0.972x | 3.860x | 1.000x |
| Independent-seed holdout | changed-paced-to-fast | 84.7 | 134.1 | 80.1 | 0.946x | 1.583x | 1.000x |

**Transition gate PASS:** worst guarded/static ratio 1.085x versus unguarded 4.178x; excess median regression reduced 97.3%. All confirmation/holdout body ratios exactly 1.000x. The old fast-to-slow failure reproduced and was contained. The first full-mode development trial also passed the <=1.10x transition test. Manifest header changes were not consistently detected (TLS/request overhead confounds phase timing); independent scenario/byte guard successfully contained bandwidth-only and other missed changes. This does not imply live detection of physical bandwidth or guaranteed performance outside tested conditions.

## Steady-state performance — no-regression gate

| Workload | Connection | Static ms | Guarded ms | Guarded/static | Best forced code path (ms) | Guarded/raw body |
|---|---|---:|---:|---:|---|---:|
| sparse-random-update | fast-loopback-unknown | 102.6 | 86.7 | 0.845x | whole (81.6) | 0.7501x |
| sparse-random-update | paced-25Mbps-60ms-unknown | 1224.9 | 1202.3 | 0.982x | fixed (1191.7) | 0.7501x |
| shifted-mixed-update | fast-loopback-unknown | 80.4 | 75.9 | 0.944x | fixed (70.7) | 0.1494x |
| shifted-mixed-update | paced-25Mbps-60ms-unknown | 358.9 | 387.5 | 1.080x | cdc-zstd (377.2) | 0.1494x |
| unrelated-compressible | fast-loopback-unknown | 124.2 | 120.2 | 0.968x | whole (84.2) | 0.0004x |
| unrelated-compressible | paced-25Mbps-60ms-unknown | 199.7 | 230.4 | 1.153x | fixed-zstd (202.6) | 0.0004x |
| real-arf-tar | fast-loopback-unknown | 89.0 | 78.4 | 0.882x | whole-zstd (84.2) | 0.1174x |
| real-arf-tar | paced-25Mbps-60ms-unknown | 423.8 | 416.4 | 0.983x | whole-zstd (392.4) | 0.1174x |

**Steady-state per-group gate FAIL:** 6/8 groups faster; geometric mean 0.975x passes <=1.02, worst 1.153x fails <=1.10. All eight guarded choices were identical to the static selections. The unrelated-compressible paced regression used identical 1,679 HTTP-body bytes, two requests and whole-Zstd mode in both arms. Its variable per-trial client CPU and whole-decoder CPU timings indicate a measured execution-time issue, not a selection error; small sample count and shared CPU variability preclude causal attribution. No threshold adjustment, selective exclusion, or default promotion.

## In-process component efficiency

64 MiB missing-chunk ablation, seven randomized repeats per arm, mandatory SHA in both. Median process CPU 142.54 ms → 61.67 ms; ratio **0.433x**, **56.7% lower CPU** for these operations. Exact digest oracle all 14 trials. ALG_INPROCESS only; does not include network, decode, file writes or final artifact SHA.

## Independent competitive vulnerability and research fix

Zstandard CLI 1.5.7 reference-delta creation/decode on the exact same authenticated prior/current artifact pairs: 8/8 exact offline outputs. Lowest patch size across published levels 3 and 9 below. ARF column is selected artifact payload *excluding manifest*, not total wire cost. Independent patches omit signed-release metadata/TLS/ACL; no elapsed or CPU ratio is claimed across unlike boundaries.

| Workload | Current guarded artifact payload | Best external patch bytes | Bounded signed reference bundle (bytes) | Signed research bundle reduction vs payload |
|---|---:|---:|---:|---:|
| sparse-random-update | 3,145,728 | 49,593 | 50,003 | 98.41% |
| shifted-mixed-update | 626,384 | 8,539 | 8,899 | 98.58% |
| unrelated-compressible | 453 | 470 | 5,800 | -1180.35% |
| real-arf-tar | 708,007 | 24,467 | 23,914 | 96.62% |

The external patch is substantially smaller for sparse/shifted/TAR updates. The new signed-base research prototype closes that byte gap in these offline cases; it uses level 9 compression with explicit 8 MiB base/target/window limits, signed exact base/patch/target hashes and size, independent trusted signer + pinned target, bounded frame decoding with no trailing data, and independent cmp. All 32 enumerated malformed/tampered/wrong-key/wrong-base/wrong-target/oversized tests were denied. The unrelated-compressible case shows the opposite: whole-Zstd wins, so retain conventional alternatives. Size table includes research metadata and signature, but not release auth/freshness/HTTP headers/manifest integration; no network or installation claims.

## Production disposition and highest-leverage next build

- **E08/X02:** robust optional learning implemented; transition gate passes, steady-state gate fails. Default remains static. Profile confidence, service cost calibration and larger repeated real-network tests remain necessary.
- **V03/V08:** independent binary-delta baseline reveals a gap that chunk reuse alone cannot cover; the signed reference research path is promising, not a production winner. Add release/3 conditional signed exact-base patch representation and compare with raw whole, whole-Zstd, fixed/CDC, and independent delta delivery under identical trust/cost boundary.
- Design base selection and publisher storage costs (few eligible prior versions, measured economics), signed base/target/patch extent and hash, authorized release endpoints, exact base verification, bounded streaming/decoder memory, safe pre-transfer fallback, retry/restart/tamper/expiry/rollback. Current experimental reference code is deliberately outside the shipped wheel, limited to <=8 MiB and not an authoritative versioned release protocol.
- Next after reference integration: authenticated multi-range batching to avoid round trips without fetching reusable gaps; then bounded parallel authorized sources and real multi-host shaped tests. Test cold install vs competent compressed HTTPS and independent patch competitors, include publisher CPU/storage and cost; expand Windows package, load/soak, recovery and independent security/licensing before distribution.

## Evidence and reproducibility

Frozen engineering gates in PROTOCOL.md. Full results: transitions.json, transition-confirmation.json, steady.json, holdout.json, cache-ablation.json, external-patch.json, reference-patch-research.json. Final regression and earlier failed integration output preserved, plus wheel build/scope/smoke logs, checksum and scoped SBOM. See README_RELEASE_ROBUST.md for commands. Synthetic fixtures regenerate from seeds; real ARF TAR pair hashes recorded; separate local fixture archives not bundled. No true WAN, Windows, independent production security review, or cost-calibrated holdout passed. No Git remote configured; local source commits only. Wheel checksum is not package signing/provenance certification.

Code: 8e36f55 (robust release engine), fc11e55 (offline reference prototype and regression fixture revision), branch release/fusion-robust-selector.
