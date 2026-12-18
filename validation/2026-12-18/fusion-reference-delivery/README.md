# ARF-GTA Fusion v0.1.0a6 — Sprint 6 signed reference delivery evidence
**Greg Allen | Quasar Technology & Clean Energy Services Inc. | 2026-12-18**

**Private controlled engineering alpha; public/paid production release NO-GO.**

## Delivered

- Release/3 signed exact-base conditional patch: Ed25519-signed base size/hash and encoded patch size/hash under existing immutable release pin, target artifact SHA, project/version, expiry and signer/root authorization. Existing release/1 and /2 remain supported.
- Operator explicitly supplies a prior artifact. Publisher creates conventional independent representations and bounded level-9 Zstd reference patch; only publishes reference if threshold clears best independent whole encoding; verifies patch reconstruction before signing and committing. At most one base and at most 8 MiB base/target/window.
- Client independently verifies exact prior bytes before requesting patch, enforces representation ETag, ACL, signed encoded/decoded bounds, frame window, full coverage, exact base/patch/target digest, final staged file and atomic monotonic commit. Missing or wrong base allows conventional auto selection only before transfer. Corrupt/unauthorized patch never silently downgrades. Whole bounded patch retry, no partial-patch resume.
- **131/131 final regression tests passed** (v5 121), including 10 new reference integration/security and boundary cases. Initial suite of 130 also passed. Compiler-free installed Linux CPython 3.12 wheel passed reference delivery across signing-key rotation, exact target installation and old-release rollback denial.
- **426/426 exact matched client outputs**, plus **24/24 prior verified training downloads** (450 total). Independent cmp outside client timing in each case, actual TLS over separate local processes, app-paced 25 Mbps and added 60 ms request delay; no genuine WAN claim.

## Matched deployment-shaped results

Primary initial full sweep (4 MiB synthetic cases use the unchanged encoder branch in final build); actual TAR repeated after tuning; fresh holdout seed 99017 uses 6 MiB synthetic fixtures. The original seed-73991 holdout exposed the hash-table defect and is development evidence after tuning, not an untouched final holdout. All raw trials retained. Strongest conventional mode means fastest forced internal nonreference arm by median wall; all arms share exact same release metadata, base state, TLS and authorization. HTTP body includes manifest and artifact/patch payload, excludes HTTP headers/TLS framing. All time medians descriptive (3 primary, 2 holdout); not independent significance tests.

| Run | Workload | Link | Auto mode | Auto body (B) | Fastest conventional body (B) | Auto median ms | Fastest conventional median ms (mode) | Auto / conventional wall | Auto / no-ref wall |
|---|---|---|---|---:|---:|---:|---|---:|---:|
| Initial primary | sparse-random-update | fast-loopback-unknown | reference-zstd | 50,847 | 3,146,993 | 105.9 | 89.4 (fixed) | 1.184x | 1.152x |
| Initial primary | sparse-random-update | paced-25Mbps-60ms-unknown | reference-zstd | 50,847 | 3,146,993 | 219.4 | 1188.4 (fixed) | 0.185x | 0.181x |
| Initial primary | shifted-mixed-update | fast-loopback-unknown | reference-zstd | 10,202 | 1,583,246 | 137.2 | 72.2 (fixed-zstd) | 1.901x | 1.713x |
| Initial primary | shifted-mixed-update | paced-25Mbps-60ms-unknown | reference-zstd | 10,202 | 628,107 | 225.7 | 358.4 (cdc-zstd) | 0.630x | 0.566x |
| Initial primary | unrelated-compressible | fast-loopback-unknown | whole-zstd | 1,679 | 4,195,530 | 115.3 | 73.8 (whole) | 1.563x | 0.973x |
| Initial primary | unrelated-compressible | paced-25Mbps-60ms-unknown | whole-zstd | 1,679 | 1,679 | 203.7 | 196.6 (whole-zstd) | 1.036x | 1.007x |
| Initial primary | real-arf-tar | fast-loopback-unknown | reference-zstd | 25,298 | 6,043,405 | 186.8 | 74.4 (whole) | 2.511x | 2.363x |
| Initial primary | real-arf-tar | paced-25Mbps-60ms-unknown | reference-zstd | 25,298 | 712,590 | 264.2 | 387.3 (cdc-zstd) | 0.682x | 0.620x |
| Initial development holdout | sparse-random-update | fast-loopback-unknown | reference-zstd | 2,001,010 | 3,147,415 | 152.2 | 104.0 (fixed) | 1.464x | 1.330x |
| Initial development holdout | sparse-random-update | paced-25Mbps-60ms-unknown | reference-zstd | 2,001,010 | 3,147,415 | 851.7 | 1246.4 (fixed) | 0.683x | 0.675x |
| Initial development holdout | shifted-mixed-update | fast-loopback-unknown | reference-zstd | 10,691 | 3,156,266 | 154.3 | 77.5 (whole-zstd) | 1.991x | 1.762x |
| Initial development holdout | shifted-mixed-update | paced-25Mbps-60ms-unknown | reference-zstd | 10,691 | 1,408,804 | 227.1 | 616.2 (cdc-zstd) | 0.369x | 0.367x |
| Tuned primary TAR | real-arf-tar | fast-loopback-unknown | reference-zstd | 25,259 | 709,812 | 177.0 | 75.4 (whole-zstd) | 2.348x | 1.457x |
| Tuned primary TAR | real-arf-tar | paced-25Mbps-60ms-unknown | reference-zstd | 25,259 | 709,812 | 282.4 | 386.0 (whole-zstd) | 0.731x | 0.703x |
| Fresh tuned holdout | sparse-random-update | fast-loopback-unknown | reference-zstd | 51,293 | 6,292,975 | 138.2 | 108.8 (whole) | 1.270x | 0.993x |
| Fresh tuned holdout | sparse-random-update | paced-25Mbps-60ms-unknown | reference-zstd | 51,293 | 3,147,247 | 212.6 | 1306.1 (fixed) | 0.163x | 0.168x |
| Fresh tuned holdout | shifted-mixed-update | fast-loopback-unknown | reference-zstd | 10,601 | 6,301,647 | 183.8 | 83.2 (whole) | 2.210x | 1.608x |
| Fresh tuned holdout | shifted-mixed-update | paced-25Mbps-60ms-unknown | reference-zstd | 10,601 | 1,378,706 | 268.6 | 618.3 (cdc-zstd) | 0.434x | 0.442x |

## Gate disposition (unchanged thresholds)

- **Correctness/security PASS:** independent bytes and final regression, explicit pretransfer-only fallback, negative tests and wheel smoke.
- **Target paced gate PASS:** minimum body reduction 96.4%; minimum median elapsed reduction 26.9% vs fastest forced conventional.
- **Primary fast-loopback gate FAIL:** worst 1.713x no-ref auto median (allowed 1.10x). Do not claim universal/reference latency superiority.
- **Unrelated compressible control PASS:** inferior patch omitted; worst same-mode auto/no-ref 1.007x.
- **Fresh holdout paced gate PASS:** minimum body reduction 98.4%; minimum median elapsed reduction 56.6%. Fast holdout worst 1.608x no-ref. Original seed-73991 sparse holdout failed byte gate; preserved and not counted as fresh after tuning.

## Publisher tradeoffs and reference size

| Workload/revision | Reference bytes | Ref publisher CPU ms | Conventional publisher CPU ms | Additional publisher logical bytes |
|---|---:|---:|---:|---:|
| sparse-random-update (primary) | 49,582 | 224.3 | 74.7 | 49,786 |
| shifted-mixed-update (primary) | 8,479 | 180.6 | 36.0 | 8,682 |
| unrelated-compressible (primary) | 0 | 110.6 | 39.5 | 0 |
| real-arf-tar (primary) | 23,454 | 459.0 | 115.6 | 23,658 |
| sparse-random-update (fresh holdout) | 49,774 | 459.3 | 118.8 | 49,978 |
| shifted-mixed-update (fresh holdout) | 8,602 | 419.3 | 55.7 | 8,805 |

Publication timing is descriptive separately invoked publication in the same process; peak RSS is cumulative there. Reference generation/decode validation can be expensive for an unprofitable patch, and reference CPU/storage must be amortized against actual download fan-out. Only one explicit base is supported; no automatic base/version retention economics or cross-audience policy enforcement yet.

## Failed larger-file encoder diagnostic: controlled table ablation

Same 6-MiB sparse seed 73991 input; fresh separate codec processes, three randomized repetitions per table, exact roundtrip. Offline compression CPU only; peak RSS includes process and fixture.

| Encoder | Patch bytes | Median compression CPU ms | Median process peak RSS MiB |
|---|---:|---:|---:|
| Initial hash log 21 | 1,999,323 | 82.9 | 66.5 |
| Tuned hash log 23 | 49,774 | 305.8 | 124.5 |

Only bases above 4MiB use the larger bounded search table in final build; encoder level and default chain log unchanged. This increases publisher memory requirements; larger tables do not guarantee optimum patch size.

## Small-response latency investigation

Five randomized matched trials per selector and profile on initial encoder. Both arms over actual TLS; socket option explicitly on or off after handshake. These are exploratory/diagnostic, with possible shared-host CPU variability. Final server supports opt-in --tcp-nodelay; prior default retained and regression/wheel smoke passed.

| Workload | Socket setting | Auto reference ms | Auto-no-ref ms | Auto / no-ref |
|---|---|---:|---:|---:|
| sparse-random-update | fast-loopback-nagle | 100.8 | 115.4 | 0.873x |
| sparse-random-update | fast-loopback-nodelay | 109.4 | 44.5 | 2.461x |
| shifted-mixed-update | fast-loopback-nagle | 143.9 | 81.7 | 1.761x |
| shifted-mixed-update | fast-loopback-nodelay | 46.2 | 45.5 | 1.015x |
| real-arf-tar | fast-loopback-nagle | 140.6 | 77.5 | 1.814x |
| real-arf-tar | fast-loopback-nodelay | 83.0 | 54.4 | 1.526x |

TCP_NODELAY improved shifted-update reference absolute latency materially but did not uniformly make reference faster than conventional reuse. Base hashing, decode, local final verification and host variability remain. No global default promotion.

## Remaining priorities

1. Enforce production base provenance and same-audience authorization. Current target signer explicitly authorizes exact base hash; target ACL governs patch. No separate historical base release ID or base ACL is signed. Operators must not use restricted cross-tenant bases in broader-audience patches. Old clients reject release/3; coordinate upgrades.
2. Extend reference to large files with bounded independent base/target windows or segment-level signed patches, strict per-segment memory limits, version retention/storage economics, durable resume and failure recovery. Existing large whole/fixed/CDC paths continue unchanged; 8 MiB cap is file/window size, not total memory.
3. Fix fast-link decision/measurement gap without regressing stale-link protection: profile base verification and per-codec cost, distinguish byte-cost and minimum-latency goals, use conservative measured confidence and compare all alternatives. Probe-free and holdout evaluation.
4. Add authorized disjoint multi-range batching and bounded parallel transfer; measure against independent deployed competitors (external reference patch engine and range downloader under identical signatures, base checks, TLS, and publisher costs). Prior independent Zstd CLI patch comparison was offline; current reference path uses the same compression family, not a claim of proprietary algorithmic superiority.
5. Real multi-host networks, packet loss, Windows installer, external security/license review, signed/provenance-verified release packages, pilot and commercial support. No earlier production gate was waived.

## Reproduction and provenance

PROTOCOL.md and TUNING_PROTOCOL.md predefined criteria and document exploratory correction. Raw files matched.json, holdout.json, latency-ablation.json, tar-tuned.json, holdout-tuned.json and table-ablation.json preserve all arms. README_RELEASE_REFERENCE.md documents usage. Synthetic fixtures generated from recorded seeds; historical real ARF TAR pair is external local input (hashes recorded, not redistributed in bundle). Wheel checksum not a package signature; SBOM scoped to wheel and installed Python runtime dependencies. Git branch release/fusion-reference-delivery; implementation commits d29f767 and bfcc8dd. Local commits only; no configured Git remote, remote CI or public deployment.
