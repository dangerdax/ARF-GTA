# ARF-GTA Fusion — Sprint 3 adaptive HTTPS production evidence

**Date:** 2026-12-17 (user-local date). **Version:** 0.1.0a3 engineering build.
**Local base:** 8252bf0; branch release/fusion-adaptive-codecs.
**Release gate:** NO-GO for unrestricted customer distribution. Compression and adaptive delivery integrated; security, package and comparative gates remain open. No remote PR, CI run, or independent audit.

## Engineering work

- Signed release/2 representation schema; optional publisher `--compress` generates continuous whole Zstd and per-chunk fixed/CDC Zstd-or-raw packs. Each retained representation size, digest and frame lengths are signed. Default retain threshold 8% (operator configurable 1–90%); matched comparator experiment deliberately uses 1% to include weak compressed candidates.
- Same ACL-scoped HTTPS service, offline-root trust policy, Ed25519 manifest and SHA-256 artifact pin for every forceable mode. Raw v1 compatibility kept. Bounded decompression, signed extent/digest checks, no integrity-error fallbacks, final atomic output.
- Cost-based selection among six modes, operator throughput/latency priors, explainable estimates, bounded advisory prior inventory and verified reuse. Cold repeated chunks can be downloaded once and reconstructed from verified staged bytes. No measured WAN telemetry or model training.
- Linux CPython 3.12 x86_64 wheel built and installed in a separate venv; compiler-free CLI smoke passed compressed cold download, v2 signed update and root-policy rollback denial. Runtime dependencies reused from host; no clean customer install. Updated scoped CycloneDX SBOM includes pinned Zstandard dependency and native version.

## Experiment boundaries and counts

All compared modes use a common signed RELEASE/2 manifest within each workload, same ACL and root trust, identical source bytes and `cmp` oracle. Publishing occurs before client measurement. Clients and HTTPS service are distinct Linux processes. The fast profile is real local unshaped HTTPS; 80 Mbps/40 ms profile is app-level paced writes and artificial per-request delay, not kernel WAN emulation or real internet. Metrics are HTTP response-body bytes including signed manifest, excluding TLS/TCP/HTTP headers. Two trials per strategy/profile: preliminary and noisy (other sandbox work overlapped), not statistical confidence or an SLO. These experiments do not reproduce the previous 50 GiB raw capacity with compression.

| Experiment | Verified matched transfers | Scope |
|---|---:|---|
| Initial matched HTTPS | 172 | Seven cases, five synthetic and two formats of actual ARF repository pair, 1% pack threshold |
| Tuned matched HTTPS | 172 | Same conditions, skip unnecessary scans, advisory inventory changes |
| Warm-prior HTTPS | 100 | Two held-out synthetic 8 MiB update cases plus same actual ARF release pair formats, 1% threshold; eight additional separately verified seed installs |
| Default-policy HTTPS | 32 | Cold repeated binary and actual ZIP pair, default 8% threshold |
| **Total** | **476** | All exact, plus eight verified prior seed downloads |

Earlier and tuned measurements intentionally preserved. Actual ARF source packages built using git archive at fb6f20c and ee56fa4, same ARF/ prefix. No third-party proprietary data was used or distributed.

## Tuned and warm examples, paced 80 Mbps/40 ms

Comparison to the explicit **raw whole HTTPS** control, not a claim of winning against optimized conventional baselines. Lowest-wall competitor varies; each row uses medians of two local trials.

| Experiment / workload | Auto plan | Raw HTTP body | Auto HTTP body | Byte reduction | Raw wall s | Auto wall s | Fastest forced mode / wall s |
|---|---|---:|---:|---:|---:|---:|---|
| matched-https / cold-compressible | whole-zstd | 4,195,525 | 1,674 | 99.96% | 0.573 | 0.189 | whole-zstd / 0.194 |
| matched-https / cold-incompressible | whole | 4,195,364 | 4,195,364 | 0.00% | 0.586 | 0.582 | whole / 0.586 |
| matched-https / sparse-random-update | fixed | 4,195,365 | 3,146,789 | 24.99% | 0.675 | 0.527 | cdc / 0.586 |
| matched-https / shifted-mixed-update | cdc-zstd | 4,204,016 | 627,904 | 85.06% | 0.608 | 0.287 | cdc-zstd / 0.260 |
| matched-https / unrelated-compressible | whole-zstd | 4,195,530 | 1,679 | 99.96% | 0.585 | 0.234 | cdc-zstd / 0.211 |
| matched-https / real-arf-zip | whole | 777,334 | 777,334 | 0.00% | 0.215 | 0.220 | fixed / 0.212 |
| matched-https / real-arf-tar | whole-zstd | 6,043,201 | 709,608 | 88.26% | 0.848 | 0.322 | whole-zstd / 0.239 |
| warm-prior-https / sparse-random-update | fixed | 8,390,178 | 3,147,298 | 62.49% | 1.005 | 0.585 | fixed / 0.619 |
| warm-prior-https / shifted-mixed-update | cdc-zstd | 8,398,963 | 256,581 | 96.95% | 1.029 | 0.263 | cdc-zstd / 0.210 |
| warm-prior-https / real-arf-zip | whole | 777,334 | 777,334 | 0.00% | 0.208 | 0.200 | cdc / 0.202 |
| warm-prior-https / real-arf-tar | whole-zstd | 6,043,201 | 709,608 | 88.26% | 0.759 | 0.277 | whole-zstd / 0.218 |
| production-default-https / cold-repeated-binary | fixed | 12,585,166 | 4,196,558 | 66.65% | 1.548 | 0.758 | fixed / 0.648 |
| production-default-https / real-arf-zip | whole | 776,992 | 776,992 | 0.00% | 0.218 | 0.222 | whole / 0.218 |

The auto selector achieves large bandwidth savings against raw whole transfer on compressible or reusable content, while avoiding ineffective recompression when it has little benefit. In the warm shifted workload, conventional forced CDC+Zstd reaches the same data volume as auto. In several fast-loopback or paced cases, a forced conventional strategy remains faster. **There is no universal performance superiority or passed comparative release gate.** The meaningful differentiator under investigation is cost-aware selection and secure lifecycle integration.

## Specific engineering findings

- Warm verified inventory auto planning ranged from 0.107 to 2.145 ms in observed individual trials, with per-cell medians generally under 1.3 ms. Each reuse was revalidated; corruption test passed. Before-policy scan costs on several unindexed updates were tens of milliseconds; no matched wall-time guarantee.
- Actual ZIP retention: with 1% threshold, 3,049,577 logical bytes stored for 776,283-byte original (3.93x). New default 8% drops all weak packs and retains 776,992 bytes (1.001x), a 74.52% stored logical byte reduction. Publication still pays the cost of trying encodings; retention/storage benefit only.

- Prior inventory is advisory (one 16 MiB capped inventory per private SQLite state); final and reused chunk digests, signed policy and rollback gates remain unchanged.
- Publisher CPU, storage, application bytes, client CPU and server CPU are in each JSON. Full pack precomputation can consume extra space even when dropped; require storage sizing/retention controls and measured economics.
- The original matched experiments preceded the final default 8% threshold/cold-repeat change; comparator arms used 1% deliberately and no repeated-binary fixture. The default-policy 32-trial run exercises the final default threshold and new cold-repeat logic.

## Acceptance checklist mapping (partial evidence only)

| Area | Progress | Remaining |
|---|---|---|
| E07/E08, V03/V05 | Six secure HTTPS modes, signed compressed lengths/bounds, explainable selector and conventional force modes, 476 matched verified transfers. | Diverse licensed real packages, active network estimation, independent holdout and randomized order/repeated WAN tests with actual wire bytes; equal production comparators beyond included methods. |
| E03/E04/E09 | Prior inventory hints, restart-safe compressed range and corrupt-prior recovery; atomic output preserved. | Dense large compressed artifacts, 10/50 GiB delta+resume, storage budgets and under-pressure recovery. |
| SEC05/SEC06 | Bounded Zstd parser integration tests; dependency pinned, scoped SBOM updated. | Full fuzz/resource exhaustion and dependency audit, hash-locked supply chain, signed packages and independent security review. |
| P01/P05/P06 | New Linux engineering wheel, CLI strategy help, operating guide, checksum, smoke. | Remote CI and independent builds, Windows/macOS install, release signing, clean customer install. |
| V08 | Raw HTTPS savings demonstrated and strong conventional baselines included. | Higher sample counts and genuine WAN / customer workload economics; target gate remains unpassed. |

**Next sprint:** replace static network/CPU priors with measured bounded profiles, select publisher representations by actual delivery/storage economics, add truly diverse authorized release pairs and larger compressed transfer/failure tests; clean packaging and externally reviewed controls in parallel. Public commercial release remains NO-GO.
