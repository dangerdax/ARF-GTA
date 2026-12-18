# ARF-GTA Fusion / release engineering alpha

**Development build — controlled Linux environments only. Not a production release.**
This layer is separate from the historical `relayfabric/` research and `evaluation/download_fusion/` experiments. It is an actual HTTPS publisher and download client, with exact, signed artifact identity and fixed/CDC chunk reuse. It does not yet integrate the research Zstandard or network-adaptive transport policy.

## Prerequisites and quickstart

Tested here with Python 3.12 (see benchmark environment for exact version), Linux, a native C compiler, SQLite, and cryptography. Run from the repository root. Use an isolated virtual environment and an operator-owned private working directory. Windows and macOS clients are not tested; Linux locking currently uses flock.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-release.txt
python -m fusion_release.cli build-native
mkdir -m 700 release-work
python -m fusion_release.cli keygen --private release-work/signing.key --public release-work/signing.pub
python -m fusion_release.cli publish /path/to/authorized-software.bin \
  --root release-work/releases --project my-product --version 1 \
  --signing-key release-work/signing.key > release-work/release.json
```

Use a certificate and private key appropriate to the HTTPS hostname, issued by a trusted CA (or a controlled private CA). Keep the signing private key separate from the TLS service; the service only needs the published release directory and TLS credentials. In each participating shell, obtain a strong unique token from the operator's secret manager and set `ARF_RELEASE_TOKEN`; do not put credentials in shell history or command-line parameters. The default listener is loopback.

```sh
python -m fusion_release.cli serve --root release-work/releases \
  --cert /secure/server.pem --tls-key /secure/server.key --port 8443
```

Obtain the signing public key, release ID, SHA-256, project and expected numeric version through an independent trusted publisher channel—not from an untrusted download mirror. The local publish command prints those fields. From a second shell, with the same authorized token:

```sh
python -m fusion_release.cli get ./installed.bin \
  --origin https://localhost:8443 --ca /secure/ca.pem \
  --public-key /trusted/signing.pub --release-id <TRUSTED_RELEASE_ID> \
  --sha256 <TRUSTED_SHA256> --project my-product --version 1 \
  --state ./private-client-state --cache-mib 128
```

Replace the angle-bracket placeholders with actual trusted values. Omit `--ca` to use system CA trust. This requires valid hostname verification. Publish a higher version and rerun with the new verified pins and the same output/state to reuse previous verified chunks. `--previous` permits another local candidate; `--whole` downloads the entire signed artifact. No file is executed by default. A partial artifact stays separate until full verification; restarting the command can reuse its verified ranges. Keep sufficient disk space for the existing file, a complete reconstructed file, cache, metadata and publisher copies.

## Threat model / scope (draft)

| Threat | Implemented alpha control | Remaining work |
|---|---|---|
| Impostor origin, active network attacker | TLS certificate and hostname validation; no insecure toggle | Production PKI, credential distribution/rotation, external review |
| Malicious origin or on-path artifact modification | Explicit independent release ID and SHA-256 pins; Ed25519 signature; per-chunk rehash and final full digest | Root/key rotation, revocation, signed channel and mirror discovery |
| Stale, rollback, conflicting releases | Signed expiry, local monotonic version state scoped to project + trusted public key | Clock reliability, freeze recovery, protected state, multi-key rotation; not a TUF implementation |
| Unauthorized requests | Single strong bearer token and loopback default | Individual identities and tenant authorization, secret manager, rate limits, identity lifecycle |
| Corrupt/replayed local chunk or interrupted download | Rehash reuse, fsynced staged ranges, final atomic file rename, SQLite local state | Hostile local filesystem, crash/power-loss matrix, backup/restore |
| Oversized requests, manifests or files | Strict range parsing, length checks, bounded connection count, read timeouts, 8 MiB range coalescing, 32 MiB manifest cap | Fuzz and sanitizers, cancellation, total deadline/rate quotas, slow-read and disk exhaustion stress |
| Dependency/build compromise | Pinned tested direct crypto dependency | Full dependency lock/hashes, provenance, SBOM, signed install packages and audit |

Local publisher directories, signing-key custody, client cache/state directories and target output parents are trusted and should not be writable by untrusted processes. This build is not suitable for hostile multi-tenancy. The configured artifact cap is 50 GiB; the maximum successfully tested size is tracked in the validation directory, not implied by the cap. Chunk inventories grow with artifact size. Cache quota covers cached object payloads, not total database, temporary or release storage. The single-origin fallback handles unsupported range responses; it is not an independent CDN/outage path. Raw HTTPS response bodies are not compressed. The dual-layout planner estimates missing data, not full latency or end-to-end cost. With caching disabled and no usable previous/partial file it takes the direct mode. For non-resumed updates, a provisional fixed-first policy skips the second full scan if estimated missing bytes are at most 1% of artifact size; this is a measured heuristic, not a global optimum. No adaptive WAN claim.

## Validation

```sh
python -m unittest discover -s tests -v
mkdir -p /path/to/large-scratch
TMPDIR=/path/to/large-scratch python -m fusion_release.bench --mib 1024 \
  --output validation/2026-12-17/fusion-release-alpha/streaming-1gib.json
```

The capacity run uses several complete disk copies; budget at least 7 GiB free for 1 GiB paired releases. It uses deterministic pseudo-random content, compares exact output independently using `cmp`, and uses separate publisher, server, client processes over actual local HTTPS. Its body-byte metrics exclude TCP/TLS framing. The whole HTTPS control uses the same signed metadata, not an optimized delta comparator. It is not a WAN, CPU-parity, or general superiority test. See the validation README for actual results.

## Provisional v1 decision

Focus on publishers of repeatedly updated authorized packages (e.g. large enterprise software and firmware bundles) using an on-prem publisher and CLI. This is an engineering assumption pending Greg's approval, a customer pilot and support/rights review. Do not ship public installers or expose the service publicly yet. Hermes and other external integrations remain evaluation candidates, not dependencies or marketing claims.
