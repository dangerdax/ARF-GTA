# Quasar Q5 Runtime v0.0.5 — selective compact memory
Research checkpoint, not production software. Concept: Greg Thomas Allen, Quasar Technology & Clean Energy Services Inc. Continues v0.0.4 without altering ARF release. The five-dimensional address is a logical five-bit local coordinate, not a physical dimension. Nested cells split, compute a shared center, and converge; a four-phase schedule (3,6,9,12) permutes local traversal; exact dirty-state activation and memo reuse are tested. Neither geometry nor the phase schedule alone has yet demonstrated superiority. The original operator remains unchanged; fingerprints are non-cryptographic. Authenticated state roots and feedback proofs from v0.0.3 are not integrated.

## Run the preferred experimental variant
Linux, Python 3 and C11 compiler. No external Python library for runtime/test. Native Windows not tested; WSL is an option.
```sh
cd hybrid
python3 q5.py build
python3 q5.py run host_trace.csv --verify
python3 test.py
```
The root directory is the first (eager) v0.0.5 experiment; hybrid/ is the follow-up retaining mutually exclusive compact leaf caching or four-leaf memoization. Both are kept for comparison. Input: bounded JSON or CSV epoch,index,value; contiguous complete epoch 0 vector, power-of-two size 128..1048576, later ordered epochs, zero-based index, uint32 values. Duplicate updates last-write-wins. Query scopes are aligned dyadic groups of at least 128 values. Tasks are exact telemetry count/sum/min/max and optional ordered fingerprint. Output SHA-256 is a checksum, not authentication. Real captured Linux scheduler tick deltas and physical memory/swap counters are mixed units, padded from 84 to 128; the combined sum/threshold is only a mathematical replay test, not a physically meaningful metric or industrial/customer data.

## Verifiable evidence
Frozen protocols and SHA-256 fingerprints, independent NumPy oracle, version-identical original v4 source, identical traces and operators across comparators, shuffled run order and per-case medians. Full raw benchmark records, logs, analyses and trace metadata are in the evidence zip. Results include native construction/free, update, query, copy and digest; input preparation and independent oracle excluded. Native heap denotes requested allocations, not total RSS; sum of per-case peak bytes across disjoint cases is not a simultaneous allocation. CPU sums of per-case medians are not single-run durations. Compare fastest conventional per case (ex post), equal memory budget and flat matched policy. Timings condition-specific, no confidence interval or independent review.
| Metric | Eager (seed 437, n 32768/131072) | Hybrid (seed 827, n 65536/262144) |
|---|---:|---:|
| Synthetic exact snapshots (all engines) | 15600 | 10296 |
| Captured host replay exact snapshots (all engines) | 650 | 429 |
| Q5 primary vs v4 CPU delta | -2.11% | -21.39% |
| Q5 primary vs v4 peak heap sum delta | +23.82% | +19.42% |
| Q5 vs matched flat CPU | -1.71% | +1.25% |
| Q5 vs matched flat heap | equal | equal |
| Q5 vs ex-post best conventional CPU | +51.08% | +28.31% |
| Q5 vs best conventional peak heap sum | +130.94% | +122.74% |
| Q5 vs memory-budgeted best CPU | +35.35% | +14.55% |
| Q5 vs full cached tree heap | -84.77% | -85.31% |
| Q5 vs dense128 sparse CPU | -92.52% | -92.54% |
| Gates | 3/6 | 3/6 |

Hybrid vs eager on the SAME fresh follow-up traces: 18.41% lower total CPU and 3.56% lower summed peak requested heap. Repeated fingerprints 63.10% lower CPU, changing regime 35.90% lower CPU, scattered fingerprint 6.04% higher CPU. Fingerprint scattered vs noncompact flat: 39.81% lower CPU, but 12.02% higher CPU than matched compact flat. Selective memory is promising; geometry benefit remains unproven. Both failed CPU15, heap15 and class nonregression gates. Passing: exact, sparse/full tradeoff, tests/sanitizer. Each variant independently passes 333 scalar snapshots + 2 CSV + 13 host, 16 malformed JSON/CSV rejects, and 34 ASan/UBSan cross-engine matches, 2 invalid native updates rejected; leak detection disabled, not an independent security audit. Total benchmark snapshots 26975 including captured replay, not unique input sets.

Fresh-process native RSS probe, eager variant only: 1,048,576 values, 12 dispersed updates, 32 queried scopes, output digest identical across four engines (2496 query words each). Q5 and matched flat 17408 KiB, full tree 74752 KiB, compact dense 13568 KiB. Q5 76.71% lower RSS than full tree; 28.30% higher than compact dense. Not a hybrid RSS result. Host replay is small; Q5 not fastest. No instrumented energy counters available; no measured joules or energy savings. Unsigned checksums not tamper-proof. Independent review, real industrial trace, hardware energy, multithreading, integration and release qualification outstanding.

## Reproduce from the source/evidence archive
```sh
sha256sum -c SHA256SUMS
sha256sum -c PROTOCOL.sha256
(cd hybrid && sha256sum -c PROTOCOL.sha256)
python3 q5.py build
(cd baseline_v4 && python3 q5.py build)
(cd hybrid && python3 q5.py build)
python3 test.py
(cd hybrid && python3 test.py)
# Benchmarks require NumPy 2.3.5, tested version. Output new files, not the original evidence.
OPENBLAS_NUM_THREADS=1 python3 benchmark.py rerun-results.json
python3 analyze.py rerun-results.json rerun-analysis.json
(cd hybrid && OPENBLAS_NUM_THREADS=1 python3 benchmark.py rerun-results.json && python3 analyze.py rerun-results.json rerun-analysis.json)
# For each variant (root and hybrid):
cc -O1 -g -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer engine.c smoke.c -o smoke
ASAN_OPTIONS=detect_leaks=0:abort_on_error=1 UBSAN_OPTIONS=halt_on_error=1 ./smoke
# Eager-only RSS probe:
cc -O3 -std=c11 -Wall -Wextra -Werror engine.c fixed.c rss_probe.c -o rss_probe
for mode in q5 flat full dense; do ./rss_probe "$mode" > "rss-$mode.out"; sha256sum "rss-$mode.out"; done
```
Initial host capture rejected VmallocTotal out of uint32 range; selected explicit physical/swap counters instead, no truncation. Initial host replay could not ingest missing capture; corrected input, tests rerun. Logs preserved. Next research stage: reduce mandatory cell metadata and activation overhead under hard memory caps (same caps and optimized code for flat comparator); use predeclared gates on held-out field/population trace; external Linux and instrumented CPU energy measurements. No E8, physical optics, networking or general-purpose superiority claim.
