# ARF-GTA Fusion release/4 (engineering alpha)

This is a new transport representation layered onto the existing signed HTTPS release protocol. It does not change the original ARF research system or establish universal download superiority. Old clients supporting only release/1–3 will reject release/4; coordinate upgrades. For compatibility, publish without the new option.

## Controlled use

Use Linux, Python 3.11–3.13, the installed wheel and the existing pinned signer/offline root policy, private immutable release root, TLS certificate and scoped random-token ACL documented in README_RELEASE*. Publish base then target using the same authorized signer and project, with monotonically increasing versions:

```bash
arf-fusion publish old.tar --root releases --project my-app --version 1 --signing-key signer.key
arf-fusion publish new.tar --root releases --project my-app --version 2 --signing-key signer.key --segment-base-release BASE_RELEASE_ID
```

The second publication enables independent compression and attempts signed release/4. It must find a currently valid, signed, exact prior manifest under the same signer/project and a strictly older version, with its exact artifact verified during encoding. The pack is retained only where at least one patch exists and estimated pack bytes beat the independent whole representation by the configured threshold (default 8%). Identical or unprofitable releases stay release/2. This is not a comparison against best conditional CDC at publish time.

Serve with an ACL; grant clients **both** immutable release IDs for the conditional endpoint. Target-only clients can use independent whole/range strategies, but cannot fetch the patch pack. Legacy single-token mode cannot serve release/4 patch bytes. A denied patch is not automatically retried via an independent route; choose `--no-reference` or an explicitly independent strategy if the user is entitled only to the target. See the prior release documentation for complete commands, exact artifact/release pins, TLS and offline root key policy.

Client options:
- `--strategy auto` (default): evaluates whole/raw/independent encoded, fixed, CDC, and, if eligible, segmented reference. A configured or learned network prior is advisory. Current manifest header timing can veto speculative segmented selection under a fast-link stress scenario. No extra probe. This is not a bandwidth estimate.
- `--strategy segmented-reference`: require exact base, signed segmented pack and ACL. Use `--previous /path/to/old.tar` or retain the previously installed artifact at the output path.
- `--no-reference`: exclude both release/3 and release/4 reference routes.
- `--tcp-nodelay` on server: explicit experimental option used in this sprint's comparisons; existing default unchanged.

## Integrity and bounded operation

4 MiB same-offset windows: copy exact matching local window, patch with independently bounded raw-content Zstd dictionary, or independent raw/compressed frame. Signed manifest binds older base release ID, version, complete SHA-256 and size; each row binds target digest, base digest (where used), exact encoded length/digest. Offsets implicit from canonical order with full coverage checked. Pack digest is the range ETag; each consumed frame is separately signed and verified, not an unauthenticated ETag. Maximum 16 windows per group and 8 MiB encoded body; memory does not grow with artifact contents, but signed metadata/inventory and local database grow with segment/chunk count. Same-offset matching may lose savings on large shifts. Whole-base preflight retains exact identification; local window rehash protects against changes after preflight. No automatic fallback on corruption, ACL/TLS denial or unsupported segmented range. An ordinary base mismatch discovered before requesting a patch may select a conventional route. Output remains atomic and final full artifact SHA-256 and freshness/rollback checks are unchanged.

Each group is fsynced before a durable progress event. Restart rehashes staged windows; corrupted windows are rebuilt, verified ones reused. Interruption can lose at most the current uncommitted group of progress (up to 64 MiB logical output, not necessarily network bytes); no partial is made visible. The signed target digest gates the final commit even after resume. `reused_bytes` counts only exact copied or verified staged output bytes, not inferred dictionary reuse; `downloaded_bytes` counts reconstructed raw output from patch/independent frames. `http_body_bytes` counts actual HTTP bodies including manifest; excludes TLS/HTTP overhead.

## Known engineering limitations

- No universal performance claim: evaluate evidence for actual link and workload. Release/4 automatic selection is heuristic, may trade savings for fast-link safety, and still has CPU/I/O costs from whole-base identity, staged writes, and final digests. Low-latency throttled links can be misclassified by the conservative stress rule.
- Release/4 publication currently requires same signer and nonexpired base; key rotation and historical-signature/provenance policy need a designed extension. Legacy release/3 still has an operator-managed arbitrary-base trust audience limitation. For sensitive cross-customer updates prefer release/4, or disable references.
- Sequential single TLS connection; no congestion-aware parallel streams, disjoint multi-range request, cross-window shift matching, or WAN reliability certification yet. Same-offset window size and grouping are engineering settings.
- Artifact protocol cap remains 50 GiB and manifest cap 32 MiB; these are configured limits, not verified capacities. Inventory size can independently limit certain 50 GiB inputs. See evidence for physically tested sizes. Publisher incurs extra CPU, memory and disk compared with conventional representations.
- No public/paid release, independent audit, public CDN/HTTP2/3 testing, full Windows/macOS installer, external competitor deployment or commercial rights validation. Keep controlled deployments only.
