# ARF-GTA Fusion release/5 — window-addressed reference (private engineering alpha)

An explicit, backward-compatible publication option in the Fusion optimizer; old clients reject release/5. Release/1–4 retain their existing semantics. This is not a change to the ARF research protocol and is not a production release.

## Use

Follow [release/4 operating instructions](README_RELEASE_SEGMENTS.md) for TLS, scoped ACL, signed immutable releases, offline trust and artifact pins. Publish with the same authorized signer/project and strictly increasing version:

```bash
arf-fusion publish old.tar --root releases --project my-app --version 1 --signing-key signer.key
arf-fusion publish new.tar --root releases --project my-app --version 2 --signing-key signer.key --window-base-release BASE_RELEASE_ID
```

The publisher verifies the exact older base and its same-signer manifest, creates the same bounded window pack as release/4, and retains it only if the signed publication savings threshold is met. Scope ACL to both immutable releases for pack access. Target-only clients can use independent modes. No new runtime dependencies or external delivery service.

- `--strategy auto`: release/5 may choose window-reference, conventional whole/fixed/CDC or their available independently compressed modes. A conservative low-header-latency stress guard can veto the reference candidate; header time is not a throughput estimate.
- `--strategy window-reference`: use exact signed local windows from `--previous` or the installed artifact. Incomplete, missing or corrupted windows are fetched as signed target ranges before requesting any corresponding patch frame. Independent frames are still subject to pack authorization.
- `--strategy segmented-reference`: strict release/4-compatible complete-base verification (also supported on release/5, as a matched control).
- `--no-reference`: exclude reference routes.

## Trust and performance contract

Every copy/patch local window must equal the signed window digest before use; retained dictionary bytes are immutable buffers. A failed or unavailable local window may use an independent raw target range, checked against the signed target window digest and final complete artifact hash. Auth denial, unsupported ranges, transport/integrity failures do **not** trigger automatic downgrade. Publisher still validates full base provenance; relaxing local identity does not relax signer, key, ACL, freshness or target integrity. Durable staged groups are rehashed on restart. Output is committed atomically only after full digest verification.

At most 8 MiB of pending encoded or raw body and 8 MiB of retained dictionary bytes plus one window, within 16-row durable groups. Buffers plus Python/native decoder, metadata, inventory, and runtime overhead contribute to RSS. The client no longer hashes the entire local base in advance on window-reference. It still hashes used windows and final output. Local damage can increase requests and body bytes; candidate estimates are optimistic about same-size local windows. Reference selection is heuristic, not a guaranteed win. Publisher storage/CPU remain material. Window matching is same-offset, no cross-window shift matching.

## Remaining release gates

See the preregistered sprint protocol and exact raw trials under `validation/2026-12-18/fusion-window-addressed/`. App-paced TLS tests are not WAN or competitor certification; neither performance nor security equivalence is established outside the measured workload. Real package repositories, independent external baseline, signed cross-signer provenance, WAN and concurrent transfer stress, portability, security audit, commercial rights, customer pilot and rollback playbook remain required.
