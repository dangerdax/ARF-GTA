# ARF-GTA Fusion v0.1.0a7 — Sprint 7 segmented reference delivery evidence

**Greg Allen | Quasar Technology & Clean Energy Services Inc. | 2026-12-18**

**Private controlled engineering alpha. Public/paid release NO-GO.**

## Delivered

- Release/4 opt-in immutable older same-project, same-signer release provenance; both releases must be in one ACL grant snapshot for the patch endpoint. Base manifest verified at publication, base artifact SHA verified; legacy single-token access cannot serve segmented pack bytes. Independent methods remain.

- Signed 4 MiB windows: copy, raw-content Zstd patch, or independent frame; canonical offsets, signed base/target/encoded digests and bounded extents. Final exact SHA-256, freshness, rollback and atomic replacement unchanged. Exact-base mismatch may fall back before requesting patch only; corruption, denial, and unsupported segmented range fail closed.

- Batches <=16 windows and <=8 MiB encoded body, fsync before acknowledgment, independent rehash of staged windows on restart; reconstruction memory bounded by frames, not artifact size. Metadata grows with chunk count.

- Tuned hash_log=22, eliminated duplicate segment digest work where decoder already verifies, batched <=64 MiB logical progress, added speculative fast stress using measured manifest header latency; does not estimate payload throughput or change conventional selections on its own.

- 552/552 exact matched outputs plus 27/27 independent warm seed downloads; all original failures retained. One additional 1 GiB exact capacity download (separate capacity boundary).

## Physical 1 GiB capacity — PASS

Seed 1457283, 1,073,745,920 allocated source bytes, 1,073,745,920 allocated output bytes. Real non-sparse random binary, eight 16 KiB modifications, local prior, forced segmented mode. Actual TLS separate processes, independent cmp; not a speed comparison.

| Metric | Measured |
|---|---:|
| Reconstructed artifact | 1,073,741,824 B |
| Total HTTP body (manifest + pack) | 335,818 B |
| Signed pack | 134,343 B |
| Signed manifest | 201,475 B |
| Requests | 9 |
| Client wall | 4.044 s |
| Client CPU | 3.627 s |
| Client peak RSS | 47.50 MiB |
| Server peak RSS | 30.14 MiB |
| Publisher peak RSS | 101.82 MiB |
| Target publication wall | 21.335 s |

## Matched superiority gates (unchanged)

All arms share same immutable manifest, TLS, root trust policy, scoped ACL, exact output pins and cloned warm prior inventory; separate client/service processes, independently cmp after timed interval. HTTP body includes manifest, excludes TLS/header overhead. Per-response application pacing + delay, not WAN. Three primary/two initial holdout rounds; medians descriptive, not statistical confidence. Fastest conventional = fastest internal forced whole/raw/fixed/CDC/Zstd mode, not third-party deployed competitor. Favorable paced gate demands >=20% lower median wall AND >=80% fewer body bytes relative to fastest forced conventional. Other gates demand <=1.10x no-reference auto, and unrelated pack pruned. Fast unknown is diagnostic but same threshold.

| Run | Case | Profile | Auto selected | Fastest conventional | Auto median ms | Conv median ms | Auto body B | Conv body B | Auto/no-ref wall | Gate |
|---|---|---|---|---|---:|---:|---:|---:|---:|---|
| 16 MiB initial | sparse-random-update | fast-loopback-known-nodelay | fixed | whole | 77.3 | 80.4 | 3,150,283 | 16,781,771 | 0.924x | PASS |
| 16 MiB initial | sparse-random-update | fast-loopback-unknown-nodelay | segmented-reference | whole | 127.7 | 69.3 | 661,052 | 16,781,771 | 1.548x | FAIL |
| 16 MiB initial | sparse-random-update | paced-80Mbps-40ms-nodelay | segmented-reference | fixed | 339.1 | 584.2 | 661,052 | 3,150,283 | 0.559x | FAIL |
| 16 MiB initial | shifted-mixed-update | fast-loopback-known-nodelay | cdc-zstd | whole | 83.4 | 60.8 | 2,874,548 | 16,789,587 | 0.794x | PASS |
| 16 MiB initial | shifted-mixed-update | fast-loopback-unknown-nodelay | segmented-reference | whole | 123.9 | 57.6 | 13,241 | 16,789,587 | 1.697x | FAIL |
| 16 MiB initial | shifted-mixed-update | paced-80Mbps-40ms-nodelay | segmented-reference | cdc-zstd | 237.5 | 451.4 | 13,241 | 2,874,548 | 0.526x | PASS |
| 16 MiB initial | unrelated-compressible | fast-loopback-known-nodelay | whole-zstd | fixed-zstd | 62.6 | 74.7 | 4,177 | 5,148 | 0.906x | PASS |
| 16 MiB initial | unrelated-compressible | fast-loopback-unknown-nodelay | whole-zstd | whole-zstd | 61.9 | 59.4 | 4,177 | 4,177 | 0.733x | PASS |
| 16 MiB initial | unrelated-compressible | paced-80Mbps-40ms-nodelay | whole-zstd | whole-zstd | 142.7 | 145.8 | 4,177 | 4,177 | 0.892x | PASS |
| 48 MiB initial | sparse-random-update | fast-loopback-known-nodelay | fixed | whole | 184.7 | 164.8 | 3,155,789 | 50,341,709 | 0.993x | PASS |
| 48 MiB initial | sparse-random-update | fast-loopback-unknown-nodelay | segmented-reference | whole | 392.2 | 207.8 | 535,495 | 50,341,709 | 2.008x | FAIL |
| 48 MiB initial | sparse-random-update | paced-80Mbps-40ms-nodelay | segmented-reference | fixed | 657.6 | 757.1 | 535,495 | 3,155,789 | 0.948x | FAIL |
| 48 MiB initial | shifted-mixed-update | fast-loopback-known-nodelay | cdc-zstd | whole | 222.4 | 145.9 | 1,759,137 | 50,350,284 | 1.214x | FAIL |
| 48 MiB initial | shifted-mixed-update | fast-loopback-unknown-nodelay | cdc-zstd | whole-zstd | 173.3 | 178.1 | 1,759,137 | 25,186,509 | 0.725x | PASS |
| 48 MiB initial | shifted-mixed-update | paced-80Mbps-40ms-nodelay | cdc-zstd | cdc-zstd | 461.5 | 607.3 | 1,759,137 | 1,759,137 | 0.862x | FAIL |
| 48 MiB initial | unrelated-compressible | fast-loopback-known-nodelay | whole-zstd | whole-zstd | 184.5 | 154.1 | 10,849 | 10,849 | 1.315x | FAIL |
| 48 MiB initial | unrelated-compressible | fast-loopback-unknown-nodelay | whole-zstd | whole-zstd | 142.8 | 127.3 | 10,849 | 10,849 | 0.888x | PASS |
| 48 MiB initial | unrelated-compressible | paced-80Mbps-40ms-nodelay | whole-zstd | whole-zstd | 283.4 | 309.0 | 10,849 | 10,849 | 0.811x | PASS |
| 24 MiB tuned | sparse-random-update | fast-loopback-known-nodelay | fixed | whole | 173.2 | 100.5 | 3,151,788 | 25,171,884 | 1.355x | FAIL |
| 24 MiB tuned | sparse-random-update | fast-loopback-unknown-nodelay | fixed/segmented-reference | fixed | 162.7 | 151.8 | 3,151,788 | 3,151,788 | 0.797x | PASS |
| 24 MiB tuned | sparse-random-update | paced-80Mbps-40ms-nodelay | segmented-reference | fixed | 307.7 | 641.4 | 56,422 | 3,151,788 | 0.449x | PASS |
| 24 MiB tuned | shifted-mixed-update | fast-loopback-known-nodelay | cdc-zstd | fixed-zstd | 123.3 | 96.7 | 2,877,430 | 8,405,465 | 0.931x | PASS |
| 24 MiB tuned | shifted-mixed-update | fast-loopback-unknown-nodelay | segmented-reference/cdc-zstd | whole | 173.5 | 84.6 | 15,184 | 25,179,862 | 1.775x | FAIL |
| 24 MiB tuned | shifted-mixed-update | paced-80Mbps-40ms-nodelay | segmented-reference | cdc-zstd | 291.8 | 519.9 | 15,184 | 2,877,430 | 0.591x | PASS |
| 24 MiB tuned | unrelated-compressible | fast-loopback-known-nodelay | whole-zstd | whole | 101.4 | 113.4 | 5,845 | 25,169,296 | 1.222x | FAIL |
| 24 MiB tuned | unrelated-compressible | fast-loopback-unknown-nodelay | whole-zstd | whole | 116.4 | 103.5 | 5,845 | 25,169,296 | 1.308x | FAIL |
| 24 MiB tuned | unrelated-compressible | paced-80Mbps-40ms-nodelay | whole-zstd | whole-zstd | 193.9 | 195.3 | 5,845 | 5,845 | 0.771x | PASS |



### Disposition

- matched.json seed 71931: 6/9 gates passed, 207 exact outcomes.

- holdout.json seed 933721: 4/9 gates passed, 138 exact outcomes.

- tuned-24mib.json seed 593821: 5/9 gates passed, 207 exact outcomes.

The original 48 MiB holdout failed the paced sparse wall gate and selected CDC on the shifted case; a fresh 24 MiB run is evidence for the tuned implementation, not retroactive clearance of that larger holdout. Fast same-mode timing variation and wrong-prior selection remain weaknesses. No universal superiority or GA release claim.

## Encoder search diagnostic

Three independent 4 MiB random windows, 16 KiB prefix replacement. All nine outputs exact. Default hash_log 21 median 131,457 B; hash_log 22 median 16,782 B; hash_log 23 median 16,782 B. Median encoder CPU 76.6/165.6/187.1 ms; median process peak RSS 62.7/82.5/122.5 MiB. Selected 22 (smallest consistently effective on these diagnostics); cost shifts to publisher.

### Tuned publication tradeoffs

| Case | Segmented status | Pack bytes | Total publication ms | Conventional publication ms | Added logical storage B |
|---|---|---:|---:|---:|---:|
| sparse-random-update | retained | 50,362 | 891.1 | 476.9 | 51,775 |
| shifted-mixed-update | retained | 9,338 | 1079.1 | 363.1 | 10,968 |
| unrelated-compressible | insufficient-segment-savings | 0 | 1318.3 | 260.0 | 0 |



## Regression / release checks

----------------------------------------------------------------------
Ran 144 tests in 71.442s

OK

Initial full run failed because legacy fixture attempted new conditional mode on release/2. Fixed fixture to assert unavailable modes are rejected; no correctness threshold changed. Initial failure log preserved.

Wheel smoke: PASS (compiler-free installed CLI, reference/3 and segmented/4, root signer policy, rollback denial)

## Production checklist delta

| Item | State |
|---|---|
| E02 large artifacts | 1 GiB segmented physical capacity passed; 10/50 GiB open |
| E03 resume | Durable segmented groups, interruption and corrupted staged window tests passed; kill/power loss and disk-full matrix still open |
| E07/SEC04 manifest and scope | Release/4 verified provenance, dual grant, strict extents and range pins; older format still operator-scoped, cross-signer history open |
| E08/V03/V08 selection and superiority | Tuned independent matched evidence; no universal gate or external competitor clearance |
| V04 real WAN | Open; loopback application pacing only |
| P01/P06 packaging | Linux CPython wheel, SBOM/checksum and installed smoke; cross-platform/signature/reproducibility pipeline open |
| SEC09 independent security review | Open |
| V07/V09/V11 scale and customers | Open; 10k transfers, multi-client soak, customer pilot |

## Next engineering gate

Address double full-base scanning cost without relaxing integrity: a future signed window-addressed format can verify local windows as used, carry independently available signed fallback for missing windows, and bind provenance to authenticated older release rather than requiring a global local-base digest pre-scan. Do not count locally damaged windows as usable; no fallback on patch tamper or authorization denial. Benchmark forced and automatic modes against optimized conventional baselines, plus an externally implemented delta/download client with equal security and output verification. Test 48 MiB and real release holdouts then 10 GiB physical capacity; evaluate bounded parallel delivery on actual WAN with loss and throttling. Maintain all existing long-run and production gates.

## Reproduce

```bash
python -m unittest discover -s tests -q
python -m fusion_release.segment_ablation --output table-ablation.json
python -m fusion_release.segment_capacity --mib 1024 --work-dir /your/disk --output capacity-1gib.json
python -m fusion_release.adaptive_bench --segment-trials --warm-prior --mib 24 --rounds 3 --seed 593821 --pack-savings-pct 8 --only sparse-random-update shifted-mixed-update unrelated-compressible --output tuned-24mib.json
python validation/2026-12-18/fusion-segmented-reference/summarize.py
```

## Release limits

Linux controlled engineering only. Same signer and valid prior release currently required at publication; legacy reference/3 has arbitrary-base audience limitation. Server TCP_NODELAY explicitly enabled in matched and capacity trials, default unchanged. Publisher CPU/storage overhead measured, customer economics not established. No GitHub remote configured; local commits only. Original ARF research code remains unchanged. No third-party rights, external review or paid-public release certification implied.
