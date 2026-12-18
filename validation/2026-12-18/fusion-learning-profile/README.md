# ARF-GTA Fusion v0.1.0a4 — Sprint 4 measured delivery evidence
**Greg Allen | Quasar Technology & Clean Energy Services Inc. | 2026-12-18**

**Status: private engineering alpha; public/paid release NO-GO.**

## Implemented and verified

- Opt-in passive local bandwidth, request-header latency, reconstruction and decode service measurements; no added probe requests or bytes.
- 24-hour per-metric expiry, 32 hashed origin/trust scopes, bounded values, recent-weighted updates, explicit fallback to configured inputs.
- Persist observations only after exact signed artifact verification, authorization, monotonic acceptance and atomic installation. Failed, interrupted, retried and range-fallback sessions do not train.
- Forced modes remain forced, and without --learn the static selector is unchanged.
- **115/115 regression tests passed** (previous sprint 110). Five new tests cover expiration, local scope, bounds, live rate use and failure exclusion.
- Installed Linux x86_64 CPython 3.12 wheel passed RECORD verification, compiler-free CLI test, root-policy/key rotation and rollback denial.
- New code commit: `3b0c66e`; branch `release/fusion-measured-profile`. Original ARF v0.3 research implementation remains unchanged.

## Matched results

**198/198 exact matched HTTPS trial outputs**, plus **9/9 exact prior training downloads**, using independent cmp after timed client transfer. No failed oracle.

Three trials per available strategy. Static and learned auto have the same fallback priors (100 Mbps, 20 ms). Each arm receives a clean clone of the same previously verified artifact and profile state. The raw/whole-Zstd/fixed/CDC/mixed-pack modes have the same signed representations, root policy, ACL and authenticated HTTPS protocol. A matched forced mode is the strongest available *within this implementation*, not an independently optimized competitor. Different cases are not statistically independent; fast local timings can vary under shared-host scheduling. No confidence interval or predetermined superiority threshold was established for this sprint.

| Workload | Test connection | Static strategy | Learned strategy | Static median ms | Learned median ms | Learned / static wall | Fastest forced median ms (mode) | Learned / static body bytes |
|---|---|---|---|---:|---:|---:|---|---:|
| sparse-random-update | fast-loopback-unknown | fixed | whole | 89.7 | 80.8 | 0.900x | 82.1 (whole) | 1.333x |
| sparse-random-update | paced-25Mbps-60ms-unknown | fixed | fixed | 1194.9 | 1218.3 | 1.020x | 1191.8 (fixed) | 1.000x |
| shifted-mixed-update | fast-loopback-unknown | cdc-zstd | whole-zstd | 93.9 | 101.4 | 1.080x | 78.1 (cdc) | 3.356x |
| shifted-mixed-update | paced-25Mbps-60ms-unknown | cdc-zstd | cdc-zstd | 381.8 | 370.5 | 0.971x | 377.3 (cdc-zstd) | 1.000x |
| unrelated-compressible | fast-loopback-unknown | whole-zstd | whole-zstd | 118.4 | 137.3 | 1.159x | 93.0 (whole) | 1.000x |
| unrelated-compressible | paced-25Mbps-60ms-unknown | whole-zstd | whole-zstd | 219.4 | 221.7 | 1.011x | 203.7 (whole-zstd) | 1.000x |
| real-arf-tar | fast-loopback-unknown | whole-zstd | whole-zstd | 122.3 | 95.1 | 0.777x | 79.3 (whole) | 1.000x |
| real-arf-tar | paced-25Mbps-60ms-unknown | whole-zstd | whole-zstd | 398.1 | 394.0 | 0.990x | 397.9 (whole-zstd) | 1.000x |
| shifted-mixed-update | changed-fast-to-paced-25Mbps-60ms | cdc-zstd | whole | 364.1 | 1520.8 | 4.177x | 362.5 (cdc-zstd) | 6.695x |

Steady conditions: learned median faster in **4/8** groups; geometric mean of learned/static group medians **0.982x**; worst group **1.159x**. These are descriptive ratios, not significance tests. A same-mode difference is not evidence of a path-selection improvement; profiling persistence and sandbox variance both affect wall time.

Changed-link condition: learned/static median wall ratio **4.177x**; body ratio **6.695x**. Learned used whole; static used cdc-zstd. This is a deliberately stale training profile; prior measurements cannot predict an unobserved throughput change.

## Observed training connections

| Workload | Profile | Measured body Mbps | Measured request-to-header ms |
|---|---|---:|---:|
| sparse-random-update | fast-loopback-unknown | 4001.43 | 8.81 |
| sparse-random-update | paced-25Mbps-60ms-unknown | 24.33 | 62.76 |
| shifted-mixed-update | fast-loopback-unknown | 2221.53 | 1.24 |
| shifted-mixed-update | paced-25Mbps-60ms-unknown | 24.79 | 65.29 |
| unrelated-compressible | fast-loopback-unknown | 3594.61 | 1.31 |
| unrelated-compressible | paced-25Mbps-60ms-unknown | 24.74 | 61.79 |
| real-arf-tar | fast-loopback-unknown | 1931.74 | 2.75 |
| real-arf-tar | paced-25Mbps-60ms-unknown | 24.59 | 62.56 |
| shifted-mixed-update | changed-fast-to-paced-25Mbps-60ms | 3874.95 | 1.74 |

The shaped profiles used application-write pacing of 3,125,000 bytes/s (25 Mbps nominal), 60 ms delay per request; fast loopback was unpaced. The observed body rate includes effective service/client processing and the header time includes server/TLS effects. These are not direct network/physical hardware measurements. Raw training seeds do not establish decoder or reconstruction rate; the three-release integration test verifies both hardware rate inputs are consumed after a measured compressed range transfer.

## Checklist progress

| Production checklist item | Current engineering disposition |
|---|---|
| E08 adaptive strategy | Implemented passive learning; remains opt-in, no default promotion |
| E10 clean CLI packaging | Linux alpha wheel and installed network smoke passed |
| V01 exact oracle/regression | 115 verified tests, 207 new exact transfer outcomes |
| V03 matched conventional modes | Expanded within-product baseline comparison; independent third-party baselines pending |
| V04 network/profile reliability | Application-paced and changed-link tests completed; true WAN, disk variability, packet loss and concurrent mixed-load matrix pending |
| V08 commercial performance | NO-GO: no preregistered external cost/cold-control gate passed |
| X02 adaptive network estimator | Functional alpha; uncertainty and stale-link mitigation still open |
| P01 packaging | Linux CPython 3.12 engineering artifact only; Windows, signed distribution and support pending |

## Next sprint — uncertainty-aware selector

1. Detect stale/mismatched profiles using currently authenticated manifest timing and short/large-response distinctions; do not imply that header latency predicts bandwidth. Keep a conservative static fallback when confidence is low.
2. Track per-strategy, per-size and workload-class service costs (including planning, local IO/fsync and metadata) rather than one global decode/rebuild rate. Add a bounded recency/confidence model and use no extra requests by default.
3. Re-run same-release, fast-to-slow and slow-to-fast scenarios on multiple hosts and sizes. Freeze a holdout before tuning. Require zero oracle mismatches and a proposed no-more-than-5% P95 regression against agreed controls with >=20% cost/byte savings in a target segment, including publisher storage/CPU.
4. Separately validate Windows packaging, true WAN, failure recovery/backup, dependency vulnerability review, independent security review, third-party rights and a controlled pilot before commercial distribution.

## Reproduction and provenance

`README_RELEASE_LEARNING.md` defines interface and benchmark commands. Raw reports `matched.json` and `changed-link.json` contain all trial, seed, selected-candidate, byte, wall, CPU, server CPU and RSS data. Real workload inputs are prior ARF source TAR archives supplied in the local pair-fixtures directory; exact hashes are in the report. The included bundle does not redistribute the external fixture archive pair. Other synthetic cases regenerate from recorded seed. Prior sprint evidence remains archived.

All code and test runs were local. No Git remote is configured; no accessible matching repository was found in the GitHub connector lookup. The engineering commit is not a pushed PR or remote CI result. No public distribution was performed.

## Release verification

`regression.txt`, `wheel-build.txt`, `wheel-scope.txt`, `wheel-smoke.txt`, `sbom.cdx.json`, `SHA256SUMS` accompany this evidence. The SBOM is wheel+runtime-Python scoped, not a complete native stack security inventory. Wheel checksum is not an independent code signature.
