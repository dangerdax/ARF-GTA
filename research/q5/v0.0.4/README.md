# Quasar Q5 Runtime v0.0.4
A small runnable software research prototype, 2026-12-19. Conception: Greg Thomas Allen, Quasar Technology & Clean Energy Services Inc. Q5-Origin, diamond fabric and authenticated adaptive v0.0.3 remain untouched. No public release, production certification, general-purpose language or physical processor claim.

## Quick start
Linux tested, Python 3 and C11 compiler (GCC 14.2.0 tested). Windows users can use WSL with Python 3 and GCC; native Windows executable not supplied or tested. No third-party Python dependencies for the CLI. Extract the archive, open a terminal in q5_runtime, run:
```sh
python3 q5.py build
python3 q5.py run example.json --verify
```
Or run `sh demo.sh`. To save a new result JSON use `--output new-output.json` (exclusive creation; refuses overwriting). `--engine` allows q5_auto (default), auto_flat (same policy, no phase), adaptive_flat (no memo), dense128, full, flat4, flat32. CLI reports CPU/wall time for construction, native updates, queries, copies and receipt generation, plus process high-water RSS on Linux, native requested current/peak bytes, counters, all snapshots. Optional scalar verification runs outside timing and is deliberately slow for large inputs. SHA256 receipt is an output checksum, not an authenticated version commitment; v0.0.3 proof module is separate, not integrated. Energy value null means unmeasured.
JSON shape:
```json
{"task":"telemetry","threshold":70,"values":[0,1,2],"nodes":[1],"updates":[[[0,90]],[[1,42],[1,43]]]}
```
The short illustrative values array above is schematic only (actual length must be power of two, 128 through 1048576); use example.json for valid input. Values and threshold unsigned 32-bit. Tasks: telemetry (sum, min, max, count >= threshold), fingerprint (same plus ordered original 32-bit diamond words p/q). Sum 64-bit exact for maximum accepted size; count exact. Scope IDs use binary tree heap addressing; root 1, children 2 and 3; scope must represent >=128 aligned values (not arbitrary windows), implicit fixed size. Each snapshot returns all requested scopes. Batch updates are [index,value], zero-based; duplicates last write wins, unchanged inputs skipped. Bounded JSON 64 MiB, 4096 batches, 1024 scope IDs, each batch <=n changes; complete input prevalidated. Local process, single thread, no external network, durable persistence or service API. Output receipts use canonical little-endian uint64 words. In fingerprint mode p/q are experimental non-cryptographic state fingerprints, not collision-resistant identifiers. Telemetry example initial root sum=11008/min20/max90/count>=70=32, final root sum=11063/min0/max100/count>=70=33. Example output is generated and scalar-verified.
## New architecture and experiment
32-leaf cells with 5-bit local slots, upward diamond convergence, sparse dirty masks, previous-epoch checkpoint promotion/eviction, local and dense rebuild. Bounded cache memoizes exact 4-uint32 input tuples to corresponding complete 4-leaf computed aggregate/fingerprint state. On cold init and every fourth epoch containing at least n/32 updates, sample at most 64 distinct four-word groups with address permutation, choose memo table if >=16 exact matches in sample's bounded direct-map. Disable/free table on low repetition. Existing memo entries remain safe across updates because key is exact raw tuple and task/threshold fixed per engine instance. Direct-map replacement cannot return wrong value on a hash collision; exact equality is required. No crypto claim. Telemetry-only operation is cheap, so fixed policy disables memo there. Table n/128 entries, lazy allocate/free; allocation failure falls back safely. Peak requested native allocations explicitly charged, including memo table. No adaptive mode switch based on future traces. Conventional auto_flat uses identical key/cache layout, capacity, selection rule and operators except Q5 phase schedule. Fixed baselines use identical task semantics. 
Protocol frozen prior to execution, fresh seed 1069, two sizes 65536 and 262144, two tasks, six workloads, five repeats, seven methods. 10920/10920 exact snapshots against independently implemented NumPy full-tree oracle (1560 Q5 primary). 261/261 additional scalar exact snapshots, seven malformed inputs rejected; 34/34 sanitizer cross-engine snapshots, 2 invalid native updates rejected, activation/deactivation exercised. Initial test harness attempted reactivation via unchanged repeated values (no-op), failed expected activation counter; corrected test to actually modify repeated values each epoch, engine unchanged; preserved failed log. Memo test: two activations, one deactivation and 2046 hits. ASan/UBSan pass, leak detection disabled (previous ptrace limitation); no external audit.
CPU sum of five-run per-case medians (seconds); peak requested native bytes summed over separate cases, not single process memory or sum of simultaneous allocations. Inputs/independent oracle excluded; results copying, common SHA, native construction/free included. Native heap metric excludes allocator, stack, Python buffers and OS; wall recorded separately. CPU-time is not energy; powercap and hwmon unavailable on host, no joules or claimed energy savings. 
| Method | CPU sum s | Peak engine heap sum |
|---|---:|---:|
| dense128 | 0.98559 | 17697216 |
| full | 0.58515 | 268372416 |
| flat4 | 0.71759 | 78891456 |
| flat32 | 0.91242 | 23626176 |
| adaptive_flat | 0.59544 | 32721600 |
| auto_flat | 0.43455 | 33008320 |
| q5_auto | 0.43920 | 33008320 |
| ex-post conventional oracle | 0.37492 | 17697216 |
Primary Q5 auto vs no-memo adaptive_flat: 26.24% lower CPU, 0.88% higher requested heap. Fingerprint task alone 32.40% lower CPU; repeated fingerprint trace CPU 77.52% lower and changing-regime trace 52.86% lower than no-memo adaptive. Exact 1797794 microdiamond memo hits across representative primary traces, no memo hits for random/sparse/scatter/dense/mixed fingerprints or cheap telemetry. Repetition tests intentionally favorable; not real field data. Q5 vs dense128 across all traces: 55.44% lower CPU, but peak heap sum 86.52% higher; vs full tree memory 87.70% lower, vs dense in sparse CPU 92.88% lower. Compared against matched auto_flat Q5 +1.07% CPU and same heap; no superiority claim from orientation. Compared under same memory budget (best conventional per case) Q5 +2.43% CPU; vs unrestricted per-case best +17.14% CPU / +86.52% heap. Telemetry only +5.52% CPU versus unrestricted best; fingerprint +21.59%. Sum of per-case CPU*heap footprint products (not energy or monetary cost) +21.44% compared to per-case best conventional. 3/6 gates pass (exact, tradeoff, tests/sanitizer); CPU15, heap15 and class nonregression fail. No universal superiority. 
## Reproduce
```sh
sha256sum -c SHA256SUMS
sha256sum -c PROTOCOL.sha256
python3 q5.py build
python3 q5.py run example.json --verify
python3 test.py
# For research benchmarks only: NumPy 2.3.5 tested.
OPENBLAS_NUM_THREADS=1 python3 benchmark.py rerun-results.json
python3 analyze.py rerun-results.json rerun-analysis.json
cc -O1 -g -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer engine.c smoke.c -o smoke
ASAN_OPTIONS=detect_leaks=0:abort_on_error=1 UBSAN_OPTIONS=halt_on_error=1 ./smoke
```
Source distribution, no prebuilt libraries or executable included. Hash manifest unsigned, detects corruption against trusted reference. Benchmark results are local and not third-party reviewed. Next step: profile remaining scattered updates and native memory floor; compare equal-budget conventional adaptive policy on real telemetry traces (exact same task), measure RSS and hardware energy on instrumented host, then integrate authenticated version roots and distributed transfer only after value established. Do not conflate simulated repetition with customer demand or physical optical computation.
