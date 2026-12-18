# a11 partial synchronization — 2026-12-18

This branch imports only the experimental shadow selector and its five tests onto public a7 (36f3508). It is NOT a complete a8/a9/a10/a11 synchronization. The separate a10 source and original a9 benchmarks are unavailable. Local a11 recovery tree isolated tests: 5 passed in 0.12s; remote branch not yet tested. Local Zstandard missing; direct Git DNS unavailable. No live route override.

## Release gates
- P0: import and verify complete a8/a9 recovery source and reconcile actual a10; preserve historical evidence.
- P0: hash-locked dependencies, full regression, security review, signed integrity and fallback tests, remote CI.
- P1: real release-pair and independent holdout evaluation; rsync/Zstandard/xdelta3 comparisons; calibration and drift tests; physical 10/50 GiB tests.
- P1: reproducible Linux and Windows wheels, SBOM and checksums.
- P2: distributed concurrency, real WAN and consented customer pilot, independent audit and operational readiness.

Engineering alpha only; no commercial production readiness or superiority claim. Do not merge until reviewed.
