# ARF-GTA Fusion 0.1.0a3 — signed adaptive delivery engineering release

**Private engineering build. Not a production or paid-customer release.**
This extends the release layer from 0.1.0a2; the legacy research and release/1
formats remain separate and compatible. See README_RELEASE_BETA_FOUNDATIONS.md
for credential, offline root, release authorization and operating instructions.

## What's implemented

- Optional release/2 signed representation inventory. The publisher stores the
  original immutable artifact and precomputes conventional continuous whole-file
  Zstandard level 3 and separate fixed/CDC chunk packs. A compressed chunk is
  stored only if shorter than its raw bytes; each entire pack is retained only
  if it saves at least 8% versus the original by default (operator-configurable 1–90%). All retained sizes, representation
  SHA-256 digests, and packed frame lengths are signed alongside the original
  raw chunk and artifact digests. Publication remains atomic.
- Six delivery methods over the same authenticated HTTPS service: whole raw,
  whole Zstd, fixed raw chunks, CDC raw chunks, fixed mixed raw/Zstd chunks and
  CDC mixed raw/Zstd chunks. The representation endpoints are restricted to the
  exact authorized release ID. Byte ranges use the representation's signed
  extent and ETag, not raw artifact offsets.
- Decode limits: per-chunk known content size <=4 MiB; header window <=8 MiB,
  no external dictionary, native window limit, reject trailing data for individual
  compressed chunks, raw SHA-256 on every reused/received chunk. Whole Zstd uses
  bounded 1 MiB reads, known signed expected size, compressed body hash and 8 MiB
  decoder window; final raw SHA-256 and atomic replacement remain mandatory.
  No compression bypass on integrity/TLS/auth failure. Explicit unsupported
  range behavior may fall back to verified raw whole delivery.
- Advisory previous inventory: save the most recent successfully verified
  artifact's bounded layout inventory in the private client SQLite state. On
  updates to that output/state and matching prior size, use candidate offsets
  without rescanning the entire prior file twice. Cold transfers can also reuse repeated identical signed chunks within one artifact. **Every reused chunk is
  still rehashed**, including when a prior file was tampered with or an
  advisory index is stale. Invalid inventory is ignored. Maximum one hint
  per state directory, 16 MiB serialized cap; SQLite/WAL overhead is not
  included in the payload cache quota.
- Explainable selector: available signed sizes, estimated missing ranges,
  reused bytes, operator-supplied link and latency priors, approximate
  scan/rebuild/decode costs and selection margin. These are fixed provisional
  engineering estimates, not trained, hardware-calibrated, or actively measured
  WAN telemetry. Very cheap whole representations can skip scanning an
  unindexed prior file. Force modes for matched benchmarks and diagnostic
  reproduction; force unavailable encoded representation fails explicitly.

## Use

Install the Linux x86_64 CPython 3.12 engineering wheel with the exact pinned
runtime dependencies in requirements-release.lock (now includes zstandard).
Same install caveats, trust requirements and token setup as 0.1.0a2 apply.
The old publisher behavior is retained unless explicitly opting in. --min-pack-savings-pct can override the provisional 8% threshold; 1% is used for the matched research arms so weaker candidate encodings are available for comparison.

```sh
arf-fusion publish authorized-app.bin --root releases --project my-product \
  --version 2 --signing-key release-signing.key --compress > release-2.json
```

For a release/2 artifact, add to the previously documented authenticated get
command:

```sh
--strategy auto --link-mbps 80 --rtt-ms 40
```

These are bandwidth in decimal megabits/sec and approximate RTT in ms.
Defaults are 100 Mbps and 20 ms. Trust pins, credentials, project, expected
artifact version and SHA-256 remain required. Use the same output and state
directory for verified previous-inventory acceleration. The CLI JSON shows
actual selected strategy, requests, body bytes, and (if a decision occurred)
candidate estimates and planning time. `downloaded_bytes` is raw artifact data
received after decode, not network bytes; use `http_body_bytes` for actual
application payload accounting (manifest included; excludes headers/TLS/TCP).
An existing exact output still fetches/validates its signed manifest.

For testing, `--strategy whole`, `whole-zstd`, `fixed`, `cdc`, `fixed-zstd`, or
`cdc-zstd` forces one available path. `--whole` retains raw direct control.
Previously released release/1 manifests work as before with no compressed packs.

## Operational limits / decisions

- Storing multiple precomputed encodings trades publisher CPU/disk against
  repeated distribution bandwidth. Up to about three additional raw-sized
  representation files may temporarily or persistently exist; measured storage
  amplification is recorded in results. Enforce storage budget and retention
  externally; there is no adaptive publisher retention policy or multi-tenant
  storage manager yet. Configure compression explicitly until customer
  cost data establishes a default.
- A pack hash identifies the exact stored representation. For a partial range
  it cannot be verified in full without downloading the entire pack; each
  decoded chunk is independently checked against its signed raw digest. For
  whole compression the compressed representation hash is checked as well.
- No external CDN/independent fallback or real WAN proof yet. New release/2
  compressed paths tested at the sizes in the raw experiment; prior 10/50 GiB
  zero-rich release/1 raw capacity results do not certify compressed capacity.
- Existing package requirements remain: private state, trusted release root and
  independent pins, ACL with trusted local config, TLS verification, no automatic
  execution. Not a TUF implementation, not an independent security review.
- The adaptive policy is designed to choose a good available conventional
  method, not guarantee optimality. Compare against each forced alternative
  and include publishing/storage costs. Do not market universal superiority.

## Benchmarks

See validation/2026-12-17/fusion-adaptive-codecs/ for initial and tuned
matched HTTPS comparisons, unseeded cases, warmed verified previous state and a separate default 8% retention/cold-repeat experiment.
The fast path is actual local TLS and the slow profile is application-write
pacing plus delay per request (not real WAN, packet loss or true wire bytes).
Wall time can vary due to shared sandbox tasks, short trials, TLS scheduling
and fsync. Independent cmp verifies every completed transfer outside timing.
Historical ARF source archive pair was regenerated from Git commits fb6f20c and
ee56fa4 with constant ARF/ archive prefix.

```sh
python -m unittest discover -s tests -v
python -m fusion_release.adaptive_bench --mib 4 --rounds 2 \
  --pair-dir /path/to/local/authorized-arf-pair --output matched-https.json
python -m fusion_release.adaptive_bench --mib 8 --rounds 2 --seed 48391 \
  --warm-prior --only sparse-random-update shifted-mixed-update \
  real-arf-tar real-arf-zip --pair-dir /path/to/local/authorized-arf-pair \
  --output warm-prior-https.json
python -m fusion_release.adaptive_bench --mib 4 --rounds 2 \
  --pair-dir /path/to/local/authorized-arf-pair --include-repeated \
  --pack-savings-pct 8 --only real-arf-zip cold-repeated-binary \
  --output production-default-https.json
```


## Measured delivery profile (engineering alpha)

See [README_RELEASE_LEARNING.md](README_RELEASE_LEARNING.md) for optional verified-transfer feedback and reproducible matched testing.
