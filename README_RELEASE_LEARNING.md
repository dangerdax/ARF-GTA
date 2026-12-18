# ARF-GTA Fusion 0.1.0a4 — measured delivery profiles

**Controlled engineering release, not a public or paid-customer release.**
Read README_RELEASE_BETA_FOUNDATIONS.md for trust and credential setup and
README_RELEASE_ADAPTIVE.md for signed representations and required pins.

## Optional passive feedback

Append `--learn` to the normal authenticated `arf-fusion get` command:

```sh
--strategy auto --learn --link-mbps 100 --rtt-ms 20
```

The configured link and local CPU priors are used when a measured value is
missing or expired. With learning enabled, a clean authenticated download
that has passed the signed final SHA-256, rechecked the manifest at commit,
accepted the monotonic release and atomically installed the artifact can
update its local advisory profile. No requests or probe bytes are added.
Forced transport choices remain forced; they can gather measurements.
Without the flag the selector still uses the previous static policy.

- Body rate: completed artifact HTTP responses of >=256 KiB only, weighted
  by observed bytes and elapsed body time. This is **effective application
  delivery throughput**, not physical link capacity. Whole responses include
  client processing between reads; compressed and uncompressed bodies can
  have different service rates.
- Request header time: request start to receipt of accepted response headers,
  excluding manifest requests. Includes real service scheduling and TLS
  handshake if the connection was reestablished; not pure network RTT.
- Rebuild service rate: local range/cache/reuse work including per-batch
  durability flush and planning of adjacent misses, excluding network reads
  and measured compressed-frame decode wall time.
- Decode service rate: compressed-frame CPU time, or effective whole-stream
  CPU time (including TLS/read/write/verification-related work inside the
  decoder call). These are not controlled hardware microbenchmarks. The first
  raw whole transfer cannot measure reconstruction or decoder throughput.
- Each metric has an independent 24-hour expiry, bounded values, and a
  75% latest/25% previous observation update when an unexpired value exists.
  State stores at most 32 hashed origin/port/trust-authority scopes in the
  trusted local SQLite directory, without bearer tokens or artifact bytes.
  This is local advisory telemetry; do not migrate that state to another
  machine or across substantially different connection conditions.
- Missing/corrupt/expired profile fields revert to configured priors;
  database failures are best-effort. Interrupted downloads, integrity errors,
  transport retries and explicit range fallback do not train. A response
  that is already present and exact does not train.
- Output JSON includes selected strategy, measured metrics used, measurements
  gathered, and whether telemetry was persisted at commit. The older
  `link_mbps_prior`/`rtt_ms_prior` decision fields describe effective selector
  inputs, not necessarily the original configured values.

## Reproduce

```sh
python -m unittest discover -s tests -q
python -m fusion_release.adaptive_bench --mib 4 --rounds 3 --warm-prior \
  --learn-trials --pack-savings-pct 8 \
  --only sparse-random-update shifted-mixed-update unrelated-compressible \
  --output measured.json
python -m fusion_release.adaptive_bench --mib 4 --rounds 3 --warm-prior \
  --learn-trials --changed-link-only --pack-savings-pct 8 \
  --only shifted-mixed-update --output changed-link.json
```

Actual TLS with separate processes, identical signed releases, matched prior
state, randomized arm order, independent byte comparison; application pacing
and injected request delay are not a genuine network emulator. The changed
link experiment trains on unpaced loopback, then changes the same origin
to the paced condition; the prior profile is deliberately stale. Cold training
is separately recorded. These measurements cannot establish superiority on
arbitrary remote networks, hardware, file formats or competitor products.
Learning remains opt-in pending no-regression and link-change gates.

See validation/2026-12-18/fusion-learning-profile for current evidence.


**Newer release:** [0.1.0a5 robust optional selector](README_RELEASE_ROBUST.md) modifies learning to contain stale-profile risks.
