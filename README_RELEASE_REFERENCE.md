# ARF-GTA Fusion 0.1.0a6 — exact-base signed reference delivery

**Controlled engineering alpha. Not a public or paid production release.**
This is the signed HTTPS software-download layer; original ARF research query
protocol remains separate. See README_RELEASE_BETA_FOUNDATIONS.md,
README_RELEASE_ADAPTIVE.md and README_RELEASE_ROBUST.md for root trust,
access policy, exact pins and existing modes.

## Publish and consume

The publisher explicitly chooses one prior local artifact file; the
reference feature currently bounds both the prior and target to 8 MiB.
No base bytes are requested from the origin. The caller must own or be
authorized to use both artifacts and choose a base within the same
distribution audience/trust boundary. This version does not independently
bind the base to a historical release ID or enforce a separate base ACL;
the publisher authorizes the exact base hash in the signed target.
Do not use a restricted cross-tenant base to construct a broader-audience
patch. A future production publisher needs enforced base provenance and
audience policy.

```sh
arf-fusion publish new-release.bin --root releases --project my-app \
  --version 2 --signing-key release-signing.key \
  --reference-base old-release.bin
```

This also creates the usual signed independent compression representations.
The publisher computes a level-9 reference Zstd patch using the exact base
as raw dictionary, retains it only if it meets the configured savings
threshold (8% default) versus the best independent whole representation,
and independently decodes/compares the output before signing and atomic
publication. For bases above 4 MiB the final encoder uses a bounded 23-bit hash table after the initial six-MiB holdout exposed match-table undercoverage. Level-9 publication consumes additional CPU and RAM; retention
is not automatically beneficial compared with sub-chunk reuse on all bases.
Reference omission is explicit in publication JSON (oversize/identical
base, insufficient savings). If not retained, the release remains release/2.

With the same trusted root policy, artifact pin, version and authorization
configuration used previously, download using the usual command:
```sh
--strategy auto
```
The auto selector considers a reference patch only when the prior output or
explicit --previous file has exactly the signed size and SHA-256. Before
any patch request the client reads it into an immutable bounded buffer.
This is an extra local base check, not a network probe. If no matching base,
auto selects normal signed whole, fixed or CDC modes. Force for diagnosis
using --strategy reference-zstd (fails if no matching base) or exclude with
--no-reference. The prior learned policy remains opt-in --learn. The server offers --tcp-nodelay as an experimental socket option; do not assume it improves every workload.
Existing releases and modes remain supported by the new software; old clients
that recognize only release/1 and release/2 will reject release/3, so do not
publish release/3 to clients without coordinated version support.

## Trust and transfer bounds

- Release/3 adds a signed reference object: base length and SHA-256,
  encoded patch length and SHA-256. Existing signed target hash, layouts,
  project, version, key, expiry and independent release ID remain mandatory.
- The new /v1/releases/ID/pack-reference endpoint requires the exact
  release ACL and exact encoded-body If-Match. Only full patch responses,
  no partial range. All existing representations work on release/3.
- Validate the base bytes, patch body digest, signed expected decoded size,
  compressed frame window <=8 MiB, raw dictionary mode (dict_id=0), no trailing
  data, target SHA, and final staged-file SHA; recheck metadata expiry at
  commit, preserve monotonic root/version state, atomically replace output.
  Invalid base before transfer permits conventional auto selection. Corrupt
  downloaded patch, incorrect signature/pin, denial or invalid frame fails
  closed, never silently downgrades. Transport interruption retries the
  complete bounded patch; a subsequent invocation may restart. No patch
  byte-range resume implemented.
- 8 MiB **file/decoded-window limit**, not total RSS: base, patch, output,
  encoder/decoder working memory, TLS and client state all consume RAM.
  Large artifacts retain streaming whole/chunk paths. Do not claim large-file
  reference decompression.
- http_body_bytes is manifest + actual transfer bodies, excluding headers
  and TLS. For reference, downloaded_bytes describes raw reconstructed output
  size, not bytes sent; no invented sub-chunk reuse count. Decision includes
  base-check timing, exact base and patch sizes. Reference decode rate may
  inform the existing broad decoder profile; per-codec measurement remains
  future work.

## Evidence and reproducibility

```sh
python -m unittest discover -s tests -q
python -m fusion_release.adaptive_bench --mib 4 --rounds 3 --warm-prior \
  --reference-trials --pack-savings-pct 8 \
  --only sparse-random-update shifted-mixed-update unrelated-compressible \
  --output matched.json
python -m fusion_release.adaptive_bench --mib 6 --rounds 2 --seed 73991 --warm-prior \
  --reference-trials --pack-savings-pct 8 \
  --only sparse-random-update shifted-mixed-update --output holdout.json
```

The tuning protocol preserves the initial larger-file failure; the final fresh holdout uses --seed 99017. The initial 73991 run is a development diagnostic, not an untouched holdout after tuning. The standalone reference_table_ablation module reproduces the encoder-table effect.

For actual ARF TAR workload supply prior/current authorized pair archives
with the previous benchmark naming convention and --pair-dir plus
--only real-arf-tar. Same release metadata, seed state, signed pins,
auth and TLS for every transfer arm; separate process client/server,
application-write pacing and injected request delay, not real WAN.
Publisher also runs reference-disabled publication independently for
descriptive CPU/storage comparison; peak process RSS is cumulative in that
publisher process, not a matched incremental peak. The strongest forced
conventional arm is internal to this engine, not a third-party deployed
competitor. See validation/2026-12-18/fusion-reference-delivery for protocol,
measured gates, raw trials and remaining commercial blockers.
