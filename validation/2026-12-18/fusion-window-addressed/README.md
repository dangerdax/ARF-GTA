# ARF-GTA Fusion v0.1.0a8 — Private Sprint 8 Evidence
**Date:** 2026-12-18 | **Status:** controlled engineering alpha; NOT general release, NOT universal superiority.

## Executive record
The new signed release/5 representation retains the release/4 publisher provenance and bounded pack format but checks local eligibility per immutable window. A local missing, truncated or damaged window can fetch a verified raw target range BEFORE requesting its patch. Network authorization, TLS, range and integrity failures do not downgrade. Release/4 strict semantics and all conventional modes remain available. No change to the original ARF data plane.
Final regression: 154 tests. Primary and holdout: 375 exact independently compared target artifacts; 18 independently compared warmed installations.
Automatic and forced comparison gates below are unchanged from the locally committed PROTOCOL.md (14e398d). Small-sample medians, not significance tests. Measurements use the DEPLOY_MULTIPROCESS / Fusion HTTPS boundary: separate client/server processes, signed TLS, app pacing (not a real WAN). Forced window/exact is an ablation across that same boundary, NOT an ALG_INPROCESS CPU benchmark. All arms have the same signed release metadata. HTTP body bytes exclude TLS and HTTP framing overhead; exact cmp is outside timed region.

## Automatic selection
Paced favorable workloads: require >=20% lower wall time and >=80% fewer HTTP body bytes against the fastest forced conventional mode. Other rows: require <=1.10x no-reference automatic wall time, and an unrelated release must prune the reference pack. The fastest conventional baseline is selected by median wall time, so its byte count is that mode’s count (not the minimum across modes).

### 24 MiB / seed 714019 / 3 rounds
225 exact outputs. Automatic gates **8/9**; forced reference ablation gates **3/6**.

| Workload | Link | Auto selection | Auto / fastest conventional wall ms | Body bytes auto / conventional | Auto / no-ref wall | Gate |
|---|---|---|---:|---:|---:|---|
| sparse-random-update | fast known | window-reference | 195.7 / 153.1 (fixed) | 55,577 / 3,150,943 | 0.764x | PASS |
| sparse-random-update | fast unknown | window-reference | 150.9 / 120.8 (fixed) | 55,577 / 3,150,943 | 0.843x | PASS |
| sparse-random-update | paced 80Mbps-40ms | window-reference | 287.8 / 714.2 (fixed) | 55,577 / 3,150,943 | 0.383x | PASS |
| shifted-mixed-update | fast known | cdc-zstd | 108.1 / 98.4 (whole) | 2,021,903 / 25,179,858 | 0.918x | PASS |
| shifted-mixed-update | fast unknown | cdc-zstd | 118.6 / 137.5 (cdc-zstd) | 2,021,903 / 2,021,903 | 0.845x | PASS |
| shifted-mixed-update | paced 80Mbps-40ms | window-reference | 281.3 / 440.9 (cdc-zstd) | 15,180 / 2,021,903 | 0.628x | PASS |
| unrelated-compressible | fast known | whole-zstd | 107.7 / 109.0 (whole-zstd) | 5,845 / 5,845 | 0.996x | PASS |
| unrelated-compressible | fast unknown | whole-zstd | 144.9 / 101.3 (whole-zstd) | 5,845 / 5,845 | 1.257x | FAIL |
| unrelated-compressible | paced 80Mbps-40ms | whole-zstd | 190.2 / 203.5 (whole-zstd) | 5,845 / 5,845 | 1.085x | PASS |

Forced same-manifest window / strict (lower ratio is better). Gate requires identical HTTP body bytes, no whole-base preflight, and both lower wall and CPU medians.

| Workload | Link | Wall | Client CPU | Same body | No preflight | Gate |
|---|---|---|---:|---:|---|---|---|
| sparse-random-update | fast known | 0.955x | 0.932x | True | True | PASS |
| sparse-random-update | fast unknown | 0.838x | 0.863x | True | True | PASS |
| sparse-random-update | paced 80Mbps-40ms | 1.063x | 0.855x | True | True | FAIL |
| shifted-mixed-update | fast known | 1.185x | 1.139x | True | True | FAIL |
| shifted-mixed-update | fast unknown | 1.253x | 1.149x | True | True | FAIL |
| shifted-mixed-update | paced 80Mbps-40ms | 0.974x | 0.757x | True | True | PASS |

### 48 MiB / seed 814037 / 2 rounds
150 exact outputs. Automatic gates **4/9**; forced reference ablation gates **3/6**.

| Workload | Link | Auto selection | Auto / fastest conventional wall ms | Body bytes auto / conventional | Auto / no-ref wall | Gate |
|---|---|---|---:|---:|---:|---|
| sparse-random-update | fast known | window-reference | 249.5 / 203.1 (whole) | 60,657 / 50,341,959 | 0.704x | PASS |
| sparse-random-update | fast unknown | window-reference | 350.5 / 244.8 (fixed) | 60,657 / 3,156,039 | 0.989x | PASS |
| sparse-random-update | paced 80Mbps-40ms | window-reference | 606.8 / 773.9 (fixed) | 60,657 / 3,156,039 | 0.648x | PASS |
| shifted-mixed-update | fast known | cdc-zstd | 272.7 / 141.4 (whole) | 834,217 / 50,350,380 | 1.375x | FAIL |
| shifted-mixed-update | fast unknown | cdc-zstd | 337.4 / 161.1 (whole) | 834,217 / 50,350,380 | 1.809x | FAIL |
| shifted-mixed-update | paced 80Mbps-40ms | cdc-zstd | 596.6 / 457.9 (cdc-zstd) | 834,217 / 834,217 | 1.157x | FAIL |
| unrelated-compressible | fast known | whole-zstd | 220.4 / 161.8 (whole-zstd) | 10,849 / 10,849 | 1.105x | FAIL |
| unrelated-compressible | fast unknown | whole-zstd | 137.1 / 163.8 (whole-zstd) | 10,849 / 10,849 | 0.656x | PASS |
| unrelated-compressible | paced 80Mbps-40ms | whole-zstd | 374.6 / 315.2 (whole-zstd) | 10,849 / 10,849 | 1.378x | FAIL |

Forced same-manifest window / strict (lower ratio is better). Gate requires identical HTTP body bytes, no whole-base preflight, and both lower wall and CPU medians.

| Workload | Link | Wall | Client CPU | Same body | No preflight | Gate |
|---|---|---|---:|---:|---|---|---|
| sparse-random-update | fast known | 0.846x | 0.828x | True | True | PASS |
| sparse-random-update | fast unknown | 0.978x | 0.950x | True | True | PASS |
| sparse-random-update | paced 80Mbps-40ms | 1.387x | 1.328x | True | True | FAIL |
| shifted-mixed-update | fast known | 1.039x | 1.002x | True | True | FAIL |
| shifted-mixed-update | fast unknown | 0.728x | 0.713x | True | True | PASS |
| shifted-mixed-update | paced 80Mbps-40ms | 1.298x | 1.002x | True | True | FAIL |

## Publisher cost (not included in client timings)
Conventional publication uses the same independent encodings without generating a segment pack. Reference pruning can still cost publication CPU even when no pack survives.

| Size | Case | Retention | Reference / conventional publication wall | CPU ratio | Reference / conventional stored logical bytes |
|---|---|---|---:|---:|---:|
| 24 MiB | sparse-random-update | retained | 2.205x | 2.424x | 25,221,401 / 25,169,626 |
| 24 MiB | shifted-mixed-update | retained | 2.827x | 2.936x | 62,973,254 / 62,962,286 |
| 24 MiB | unrelated-compressible | insufficient-segment-savings | 5.761x | 6.551x | 25,178,233 / 25,178,233 |
| 48 MiB | sparse-random-update | retained | 2.172x | 2.291x | 50,392,305 / 50,339,646 |
| 48 MiB | shifted-mixed-update | retained | 2.615x | 2.730x | 125,901,189 / 125,887,932 |
| 48 MiB | unrelated-compressible | insufficient-segment-savings | 5.243x | 5.654x | 50,355,625 / 50,355,625 |

## Physical capacity
Actual physically allocated pseudorandom bytes, eight 16 KiB changes. The same release/5 pack and local prior are used for strict and window modes; fresh client process for each; independent cmp. Single matched pair at each size, not a repeated median.

| Size | Mode | Wall s | Client CPU s | Client RSS MiB | HTTP body bytes | Base preflight s | Requests |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 GiB | segmented-reference | 4.588 | 4.165 | 47.54 | 335,818 | 0.843 | 9 |
| 1 GiB | window-reference | 3.421 | 2.972 | 47.50 | 335,818 | 0.000 | 9 |
| 2 GiB | window-reference | 7.143 | 5.550 | 48.26 | 529,903 | 0.000 | 9 |
| 2 GiB | segmented-reference | 10.771 | 9.265 | 48.29 | 529,903 | 2.411 | 9 |

1 GiB physical input/output allocation: 1,073,745,920/1,073,745,920 bytes. Base publication 5.51s, reference publication 16.31s and 1,074,077,642 stored logical bytes; manifest 201,475 bytes.
2 GiB physical input/output allocation: 2,147,487,744/2,147,487,744 bytes. Base publication 13.09s, reference publication 36.90s and 2,148,013,551 stored logical bytes; manifest 395,554 bytes.

## Production and integrity
- Nine dedicated window-addressed regressions: exact/no preflight, corruption before patch request, truncated/missing prior, staged resume, raw tamper, pack tamper, dual ACL denial, post-read mutation, version/metadata and guard constraints. The original guard fixture did not trigger its intended stress case; initial failure archived and fixture corrected without changing gate or guard. Existing 144 tests retained.
- Public a7 CI audit: [run 50275041582](https://github.com/dangerdax/ARF-GTA/actions/runs/50275041582) passed Python 3.11 and 3.12, failed 3.13 due to X.509 test fixture lacking Authority Key Identifier. Reproduced the identical failure on native Python 3.13 locally, then added CA/leaf subject and authority key identifiers and leaf digital-signature key usage. Strict actual TLS health handshake on Python 3.13 passed after the fixture-only correction; no production TLS flag changed. Full 3.13 suite still unverified (zstandard dependency absent for system 3.13 in sandbox); no a8 remote CI because user requested privacy. Primary, holdout and 1 GiB benchmarks used the prior fixture on Python 3.12; 2 GiB used corrected fixture. No change to delivery code or body-byte accounting between experiments.
- Wheel build, inspection, isolated installed CLI and SBOM/checksums: see wheel logs and packaged dist files. Alpha only; no deployment or installer maturity claim.

## Weakness-led next sprint
1. **Reduce duplicate local-window SHA work.** The new path verifies a patch dictionary before request, then the existing decoder checks the immutable dictionary digest again. Measure a separately reviewed private verified-buffer decoder path, preserving independent signed encoded and target checks; strict mode unchanged. Pre-register matched timing, exact outputs, mutation/forgery/fault gates. Profile CPU decomposition in-process and end-to-end separately.
2. **Selection robustness.** Investigate decision errors versus each forced strategy, not only the no-ref auto gate. On fast links tuned forced baselines may still beat auto; same-mode variability can exceed 10% even with identical choices and bodies. In the 48 MiB shifted paced fixture CDC-zstd was estimated at 0.264s vs window-reference 0.356s (4 versus 1 data requests for window vs CDC). The selected CDC path had the lower forced median wall (458ms vs 642ms); auto nevertheless failed the favorable gate, and same-mode no-ref wall varied. Do not automatically classify this as a bad decision: batching/CPU and measurement repeatability need improvement. Add repeat counts, randomized paired ratios with confidence intervals, independent host replication and stable CPU affinity where feasible. Never revise thresholds after observing failures.
3. **Shift and mixed updates.** Profile bounded dictionary grouping and cross-window matching; compare per-window raw fallback vs whole/CDC with controlled corruption rates. Optimize memory/capacity only when exact/recovery gates stay green. Investigate a bounded publication prefilter for unrelated inputs: currently pruning a pack still pays substantial encoder cost.
4. **Real software workload and other tools.** Compare real versioned release artifacts to optimized HTTPS, Zstd+rsync/delta delivery, zchunk or content-addressed image distribution under matched trust and recovery boundaries, with actual WAN and concurrent load. No competitor superiority claimed from synthetic fixtures.
5. **Production hardening.** Trusted cross-signer historical provenance, authorization boundaries and revocation during active transfers; outside security review and fuzzing; CI on supported OS/Python matrix; runtime dependency hash locks, reproducible signed builds, license/commercial rights clearance, observability, rollback and customer pilot. Physical 10/50 GiB remains unverified; sandbox has 19 GiB free and multiple full files needed.

## Reproduce
Commands from checkout, each run in isolation. See PROTOCOL.md and raw JSON/logs.
```bash
python -m unittest discover -s tests -q
V=validation/2026-12-18/fusion-window-addressed
python -m fusion_release.adaptive_bench --window-trials --warm-prior --mib 24 --rounds 3 --seed 714019 --pack-savings-pct 8 --only sparse-random-update shifted-mixed-update unrelated-compressible --output "$V/matched.json"
python -m fusion_release.adaptive_bench --window-trials --warm-prior --mib 48 --rounds 2 --seed 814037 --pack-savings-pct 8 --only sparse-random-update shifted-mixed-update unrelated-compressible --output "$V/holdout.json"
python "$V/summarize.py"
python -m fusion_release.segment_capacity --window-trials --mib 1024 --seed 1457283 --work-dir /path/with/free/space --output "$V/capacity-1gib.json"
python -m fusion_release.segment_capacity --window-trials --mib 2048 --seed 1457284 --work-dir /path/with/free/space --output "$V/capacity-2gib.json"
```
Source, preregistered thresholds, trial medians and raw timings are kept in the private prototype. Public a7 draft PR #2 and main remain unchanged at the user’s request.
