# Quasar Q5 Runtime v0.0.6 — bounded checkpoint and dense escape milestone
Concept: Greg Thomas Allen, Quasar Technology & Clean Energy Services Inc. Research software, not production. Preserves v0.0.5 operator and public JSON/CSV aligned query scope contract. Native experimental ABI changed (requires budget/escape/hier flags, stats array 23 words; min query scope now 128 rather than 32). Version isolated from ARF. Q5 5-bit coordinates remain logical, phase rotation changes only traversal order, not computation.

## Use preferred refined variant
Linux, Python 3 and C11 compiler; WSL possible, native Windows untested. No Python dependencies for CLI. Extract archive.
```sh
cd refined
python3 q5.py build
python3 q5.py run host_trace.csv --verify
python3 test.py
```
Default q5_auto uses 11 bytes/input +4096 hard cap on requested native heap; q5_tight = 9 bytes/input +4096. Initial v6 experiment (root) used 9 and 5.5 respectively. Equal policy for auto_flat/flat_tight. Input shape, bounds, and output semantics unchanged; output receipts are checksums, not authentication. Captured host scheduler ticks and memory KiB are mixed-unit counters padded to 128; only mathematical replay, not field data or physical aggregate.

## Features and experimental choices
- Dense escape: >=40% submitted batch entries OR more than 75% dirty groups; direct update/rebuild after validating input; all no-ops skipped. Dense invalidates/releases checkpoint slots; contiguous scalar traversal bypasses adaptive management, not explicit SIMD or hardware vectorization. Dense can still use profitable exact memo. Decision per batch, no EMA or sticky mode; duplicates/no-ops may overestimate density (correctness unaffected). 
- Initial 128-input macrogroup (four 32 cells) reduced upper-tree storage, but coarse granularity destroyed scattered fingerprint performance. Refined version uses 128 for telemetry and 32 for fingerprint, each with four subgroups (32 or 8). Retain roots only down to chosen group, optional direct-mapped cache of four child roots. Promotion based on last update, dirty child count and owner age. Dense releases slots; sparse lazily allocates within budget. 
- Exact 4-leaf and 32-leaf memo, two power-of-two direct-map tables, combined allowance at most prior 4-key-only table footprint; raw ordered input is complete key, fixed task/threshold within instance. Full byte equality on lookup, even when index hash collides. 32-key hash samples selected words only as index, not cryptographic, not a proof or global cross-instance identity. Memoized complete T values, no pointers into table retained by live checkpoints, safe eviction via replacement. Compact per-leaf fingerprint cache mutually exclusive with memo. No cryptographic hash-consing, query-aware or copy-on-write snapshots yet. 
- Hard cap: before allocation, check remaining budget, charge all owned requested native heap including struct, raw, upper tree, dirty/status arrays, bitsets, slots and memo/leaf buffers. If mandatory allocation cannot fit, reject construction; optional allocation failure or denial falls back to recompute. Stack, allocator bookkeeping, external shared libs/Python and OS memory not included; no claim of process RSS cap. Small fixed overhead included. 
- Both experimental protocols hashed before execution, with fresh seeds and matched conventional policies. First experiment retained; refinement separately tested. Same data/operators, independent NumPy oracle, 3 repetitions, per-case medians; raw records and analysis in archive. CPU sums and peak heap sums across separate cases, not simultaneous memory. Measurement includes allocation, updates, query copies and receipts; oracle external. Ex-post fastest conventional per case and separately smallest heap; do not imply a single system achieves both simultaneously. Budgeted conventional means fastest measured competitor with observed peak <= Q5 peak. No confidence intervals or third-party performance review.

## Results
| Measured item | Initial v6 macro | Refined v6 |
|---|---:|---:|
| Synthetic exact snapshots (all engines) | 11232 | 12168 |
| Captured host exact snapshots (all engines) | 468 | 507 |
| Q5 CPU vs v5 hybrid (same fresh trace) | +26.63% | -11.96% |
| Q5 peak native heap sum vs v5 hybrid | -36.86% | -28.36% |
| Q5 CPU vs no dense escape ablation | -5.34% | -8.58% |
| Q5 CPU vs 4-key-only ablation | -8.46% | -9.66% |
| Q5 CPU vs matched flat | -0.98% | +0.36% |
| Q5 vs matched flat heap | equal | equal |
| Q5 CPU vs best conventional | +89.10% | +31.91% |
| Q5 heap vs lowest conventional | +40.64% | +60.52% |
| Q5 CPU vs budgeted best conventional | +45.20% | +11.46% |
| Q5 heap vs full cached tree | -90.73% | -89.41% |
| Q5 sparse CPU vs dense128 | -90.58% | -92.20% |
| Qualification gates | 3/6 | 3/6 |

Refined vs initial macro rerun on the SAME follow-up traces: CPU -33.33%, heap +13.04% (primary cap also larger). Scatter fingerprint CPU -60.87% vs macro, still +18.23% vs v5. Dense escape alone -8.58% aggregate CPU, telemetry dense -22.13% vs no escape, fingerprint dense -3.89%. Hierarchical memo -9.66% CPU vs 4-only aggregate, repeated fingerprint -66.11%, regime -20.30%; 111573 exact memo32 hits over representative refined primary workload cases (median deterministic counters, not sum over repetitions). Synthetic patterns deliberately include repetitive inputs. Tight variant -23.46% heap vs primary but +39.16% CPU. Both variants pass exactness, tradeoff and tests/sanitizer, fail CPU15, heap15 and workload class nonregression. No demonstrated geometry-specific advantage. 975 budgeted measured engine/trace/repetition cases across both experiments, zero peak budget violations. Host replay 12+13 engines, tiny trace; timings inconclusive. Each variant 405+2+13 additional scalar-verification snapshots, 16 malformed inputs rejected, 392 sanitizer cross-engine snapshots (8 mode/budget combinations; duplicate writes, rejected invalid atomic batch, bad scope, mandatory too-low cap, dense transitions and hierarchy exercised). ASan/UBSan leak detection disabled. No energy instrumentation / energy claim, no new RSS measurement, no independent audit.

## Reproduce
```sh
sha256sum -c SHA256SUMS
sha256sum -c PROTOCOL.sha256
(cd refined && sha256sum -c PROTOCOL.sha256)
python3 q5.py build
(cd baseline_v5 && python3 q5.py build)
(cd refined && python3 q5.py build)
python3 test.py
(cd refined && python3 test.py)
# NumPy 2.3.5 tested; specify fresh output paths:
OPENBLAS_NUM_THREADS=1 python3 benchmark.py rerun-results.json
python3 analyze.py rerun-results.json rerun-analysis.json
(cd refined && OPENBLAS_NUM_THREADS=1 python3 benchmark.py rerun-results.json && python3 analyze.py rerun-results.json rerun-analysis.json)
# In root and refined:
cc -O1 -g -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer engine.c fixed.c smoke.c -o smoke
ASAN_OPTIONS=detect_leaks=0:abort_on_error=1 UBSAN_OPTIONS=halt_on_error=1 ./smoke
```
Unsigned archive manifest detects modifications only relative to trusted copy. Next focus: reduce scattered fingerprint recompute (still a bottleneck) and sparse scheduling metadata, predeclare query-aware policy with same conventional budget, independently benchmark industrial workload and actual energy, then selectively authenticate promoted state without altering arithmetic or falsely equating Merkle membership with verified computation.
