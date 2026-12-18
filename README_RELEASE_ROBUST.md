# ARF-GTA Fusion 0.1.0a5 — robust optional selector

**Private engineering alpha; no public/paid production release.** This is the
separate signed HTTPS release-download layer, not the unchanged ARF research
query protocol. See README_RELEASE_LEARNING.md, README_RELEASE_ADAPTIVE.md and
README_RELEASE_BETA_FOUNDATIONS.md for the earlier release layers and trust setup.

## What's changed
- Same `--learn` CLI flag, now guarded by default when explicitly enabled.
  Without the flag the original static policy is unchanged.
- Compare authenticated current manifest request-to-header delay with the
  same prior phase (>=30 ms absolute and >=3x relative movement). A large
  difference triggers fallback to the configured selector for the transfer,
  not an inferred bandwidth measurement. If the profile predates this
  release, its missing manifest context is treated as unavailable.
- On indexed, non-resumed updates, calculate the same static candidate
  using the already-scanned signed layouts; evaluate a measured candidate
  under configured and adverse bandwidth/request-delay scenarios. Accept a
  candidate only if estimated body bytes are <=110% of static, estimated
  scenario costs <=105% of static, and estimated measured-case cost improves
  >=5%. These are modeled constraints, not promises of actual network cost,
  especially if the prior inventory is inaccurate. Forced strategies remain forced.
  No dedicated measurement requests or extra inventory scans.
- Cold, unindexed or resumed auto decisions retain configured priors rather
  than creating extra local reconstruction work.
- After clean verified commitment, reset network statistics on a detected
  discontinuity (including deletion of an unmeasured stale body rate).
  A qualified body-rate observation changing by >=4x overwrites rather than
  smoothing with the old rate. Local hardware measurements have independent
  age. Profile state remains bounded and advisory.
- Skip disabled/too-small cache operations after the mandatory chunk digest
  check, retaining all final artifact and authorization verification. Combine
  inventory/profile advisory updates into a single durable transaction after
  the authoritative atomic commit; advisory failure falls back to inventory
  persistence. No authorization or release-pin semantics change.

## Use
As in the previous release, append:

```sh
--strategy auto --learn --link-mbps 100 --rtt-ms 20
```

The CLI result now includes `decision.profile_guard` for eligible release/2
auto decisions: reason, live/prior manifest header time, change signal,
static/unguarded candidate and modeled stress-test ratios (where evaluated).
`planning_ns` is layout planning time, excluding the small guard evaluation;
end-to-end client time includes everything. Configured priors are not
physical network measurements. Even with the guard, mode transitions can
affect CPU, actual bytes and latency; this opt-in feature is not promoted
without the published evidence and further validation.

## Reproduce
```sh
python -m unittest discover -s tests -q
python -m fusion_release.adaptive_bench --mib 4 --rounds 3 --warm-prior \
  --learn-trials --guard-trials --transition-suite --pack-savings-pct 8 \
  --only shifted-mixed-update --output transitions.json
python -m fusion_release.adaptive_bench --mib 4 --rounds 3 --warm-prior \
  --learn-trials --guard-trials --pack-savings-pct 8 \
  --only sparse-random-update shifted-mixed-update unrelated-compressible \
  --output steady.json
python -m fusion_release.adaptive_bench --mib 6 --rounds 2 --seed 73991 \
  --warm-prior --learn-trials --guard-trials --selector-only --transition-suite \
  --pack-savings-pct 8 --only shifted-mixed-update --output holdout.json
python -m evaluation.download_fusion.cache_disabled_bench --mib 64 --rounds 7 \
  --output cache-ablation.json
```

The `auto-v4` benchmark arm uses the old unguarded policy on the same current
execution engine, not an independently installed v0.1.0a4 package.
Application-write pacing and injected delay over actual loopback HTTPS are
not WAN emulation. The cache ablation is in-process component CPU only.
See validation/2026-12-18/fusion-robust-selector for frozen protocol, trial
data, gate decisions and remaining limitations.

## Separate reference-patch research
The independent Zstandard CLI reference-patch comparator exposed a large-byte
gap on sparse and shifted updates. The source under
`evaluation/download_fusion/reference_patch.py` implements an **offline**,
signed exact-base reference patch proof, bounded to 8 MiB base and target and
with explicit signed frame bounds, trusted signer, patch and target digests.
It is **not in the wheel**, not a release/2 representation, and not a
deployment/authentication/version-control protocol. The experimental encoder
uses Zstd level 9, with real publisher CPU cost. It must compete against all
existing modes rather than replace them (unrelated compressible files favor
whole compression). Integrating a new signed conditional representation
requires a protocol/versioning design, bounded streaming for larger files,
base-selection/storage and recovery tests, and equal-security HTTPS trials.

```sh
python -m evaluation.download_fusion.external_patch_bench --pair-dir ../pair-fixtures \
  --steady validation/2026-12-18/fusion-robust-selector/steady.json --output external.json
python -m evaluation.download_fusion.reference_patch_bench --pair-dir ../pair-fixtures \
  --steady validation/2026-12-18/fusion-robust-selector/steady.json --output research.json
```


**Newer release:** [0.1.0a6 exact-base reference delivery](README_RELEASE_REFERENCE.md) integrates the earlier offline research into a bounded release/3 HTTPS path.
