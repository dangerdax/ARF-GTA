# ARF-GTA Fusion — Sprint 2 production evidence (2026-12-17)

**Status: engineering alpha, provisional version 0.1.0a2. NO-GO for unrestricted customer distribution.** Local base ee56fa4; branch release/fusion-beta-foundations. No remote GitHub push or review. The original ARF research baseline remains unchanged except for a new explicitly labeled real-release-pair research runner.

## Tests

- 96/96 full repository regression tests passed; 11 new sprint tests (25 total release-layer tests; historical 71 retained). See regression.txt. Tests include tenant-style release-ID grants, live rotation/revocation, malformed ACL/expiry and in-process rollback, throttling, offline-root key authorization and rotation, deny-all policy, wrong root/project/generation, anti-downgrade and exact sparse output/readiness.
- Signed installed CLI smoke passed after installing wheel in a separate venv outside the checkout with no compiler on PATH. Host runtime dependencies were reused due restricted package access. Wheel native binary and RECORD SHA-256 scope checked. Two clean same-host wheel builds were byte-identical with fixed SOURCE_DATE_EPOCH, pinned tools and GCC flags. Not an independent build or signed provenance.
- Native splitter ASan/UBSan harness passed 10,000 deterministic cases plus invalid target/capacity probes. LeakSanitizer was rejected by sandbox and disabled for rerun. No comprehensive C or Python fuzz coverage claim.
- 100 actual distinct credential/client-state downloads; all 100 independently compared with cmp, zero failures. Short load smoke, not soak; no public WAN or customer telemetry.

## Signed release capacity — real HTTPS, separate processes, exact cmp

| Logical artifact | Application body bytes | Client wall seconds | Client peak RSS MiB | Publisher peak RSS MiB | Server peak RSS MiB |
|---|---:|---:|---:|---:|---:|
| 10 GiB | 10,738,547,002 | 17.42 | 40.70 | 68.43 | 34.84 |
| 50 GiB | 53,692,777,745 | 92.28 | 85.18 | 76.61 | 56.49 |

Both output files matched byte-for-byte. They contain 64 dispersed MiB of deterministic pseudorandom data with remaining logical bytes zero. The entire logical artifact was transmitted over raw HTTPS, not compressed or skipped; sparse publication and whole reconstruction avoid wasting disk for zero regions. Full SHA-256 still hashes the logical bytes. Includes signed dual-layout metadata. 10 GiB test was before the exact zero-window boundary/digest cache optimization; 50 GiB used it. Do not interpret timing as controlled scaling; other sandbox work overlapped the runs. Bytes exclude HTTP headers/TLS/TCP overhead. Dense physical-disk capacity and 50 GiB delta/resume, real multi-host/WAN, and worst-case metadata loads remain untested.
- 100-client smoke: 100/100 passed, 1.886s wall for group, P95 1.814s, P99 1.825s; server process peak RSS 112.28 MiB. 1 MiB artifact each. Shared authenticated service, distinct credentials and client roots, separate server process, same host.

## Real release pair comparison (research boundary, not production HTTPS)

The actual prior and current ARF source trees were archived from local commits fb6f20c and ee56fa4 using git archive with constant ARF/ prefix. This used the old separate-process framed TCP research harness with shared HMAC and equal conventional modes (nine strategies, five repetitions per pair). Artifacts and oracles are identical for all modes. Reproducible provenance and exact hashes in research-real-zip.json and research-real-tar.json. No licensed third-party packages distributed.

| Workload | Verified transfers | Fusion median frame bytes | Best conventional median frame bytes | Outcome |
|---|---:|---:|---:|---|
| actual_zip_release_update | 45 | 759,014 | 756,537 (whole_gzip) | Fusion 0.33% more frame bytes |
| actual_tar_release_update | 45 | 553,188 | 543,462 (cdc_zstd) | Fusion 1.79% more frame bytes |

Both cases compared all strategies fairly within the historical research boundary; the production HTTPS engine has a different boundary. Fusion remains competitive on some cases but does NOT establish superiority against optimized conventional compression/delta. The next performance step is integrating measured direct compression and CDC alternatives into the secure release path, and learning a conservative policy using real holdouts, not forcing its own strategy. The ZIP and TAR comparisons are just one actual project release pair in two archive formats, not customer validation.

## Checklist progress by ID (no reviewed closure)

| Checklist area | Evidence this sprint | Remaining acceptance work |
|---|---|---|
| S05 / P01 / P06 / SEC06 | Versioned Linux CPython 3.12 x86_64 wheel, pinned runtime and build versions, wheel scope and record check, checksum + scoped CycloneDX SBOM, local build reproducibility; CI workflow drafted. | Hash-locked dependency acquisition, secure CI actions/provenance/signature, vulnerability/secret scans, full native SBOM, remote CI, Windows/macOS builds and actual clean-machine installs. |
| E02 | 1, 10 and 50 GiB logical capacity demonstrated (10/50 GiB sparse zero-rich; raw whole HTTPS). | Dense artifact physical storage tests, large delta/resume and worst-case inventories. |
| E05 / E06 / SEC04 / V09 | Per-client immutable release allowlists, credential expiry/live replacement, per-principal request/concurrency limits, 100 simultaneous principal downloads. | Tenant storage isolation, distributed authorization, general per-byte quotas/cancellation/backpressure, 1,000-client and long soak, failure under WAN/slow-host conditions. |
| SEC02 | Offline root authorizes explicitly pinned release-signing keys; local monotonic generation and version across rotation, deny-all revocation, mode/root pin. | TUF or equivalent signed online freshness, threshold signing, root recovery/rotation, protected persistent state, incident drills and independent audit. |
| SEC03 | TLS verified, token files owner-only, random bearer tokens and server digests, no credentials in package. | Production PKI, secret manager integration and key/token rotation workflow review. |
| SEC05 | Native 10k ASan/UBSan cases; malformed ACL and policy test suite; sparse exact verification. | Full fuzz, threat model, LeakSanitizer and parser/resource exhaustion matrix, remediation/review. |
| V01 | 96/96 complete local suite; CI recipe. | Remote CI and independently reviewed gates. |
| V02 / V03 | 90 exact framed TCP research comparator trials on actual ARF archive release pair; 9 modes each. | Customer-authorized diverse packages, equal-security HTTPS compression/delta comparison, repeated WAN and independent validation. |
| P03 / P05 / O01 | Dockerfile, hardened systemd example, local HTTPS readiness probe, CLI guide, error codes, SBOM and checksums. | Container/VM execution, deployment operations, metrics/alerts, support/backup/restore and clean-user installation. |

## No-go gates still open

Actual clean customer installation (Windows in particular), package signing and release revocation workflow, production trust/key root lifecycle, independent security audit, full software rights/license review, protected GitHub CI, diverse real release-pair WAN and total cost benchmarks, 10,000 diverse verified transfer gate, long soak, pilot/customer acceptance, legal terms/insurance/data obligations and operational support. No claim of commercial readiness, certification, or external GitHub release. Current sprint uses a separate controlled engineering package.

## Evidence reproduction

See README_RELEASE_BETA_FOUNDATIONS.md for commands and controls. The capacity runner:
`TMPDIR=/path/to/large-scratch python -m fusion_release.capacity --gib 50 --output capacity-50gib.json`.
The load runner: `python -m fusion_release.load --clients 100 --output load-100.json`.
Research comparator runner: `python -m evaluation.download_fusion.release_pair_bench --previous old.zip --current new.zip --rounds 5 --output research-real-zip.json`.
Native fuzz: compile packaging/gear_sanitizer.c + evaluation/download_fusion/gear.c with GCC ASan/UBSan; sandbox disallows leak detection. CI workflow is a recipe, not a recorded CI run.
