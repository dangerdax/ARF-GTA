# Adaptive Relay Fabric — a16 hardened origin

**Status: controlled engineering alpha, December 18, 2026.** The a15 completion receipt proves bounded transfer evidence under enrolled signing keys but does not authorize the request. This checkpoint adds a separate enforcement boundary before protected bytes are returned. No live adaptive route override, no existing protocol v0.3 change and no production security certification.

## Admission and durable evidence

- Explicit hardened configuration: TLS client certificate authentication, independently provisioned CA, existing bearer secret, release grant, client SPKI pin from the actual authenticated peer. Client uses normal certificate/hostname validation and independent server SPKI verification.
- ACL/2 with 1–4 pins per grant supports deliberate overlap and revocation, rejects shared pins, and rechecks admission on each request including existing connections. Legacy ACL/1 remains explicit compatibility mode; no automatic fallback from a hardened configuration.
- Private SQLite policy high-water mark prevents observed ACL revision rollback/conflict across restart. Redacted bounded hash-chain journal records policy changes, failures and denials, not tokens, release content, IP addresses or per-success traffic. Policy-state failure or inability to persist security events fails closed. Export checks retained sequence, linkage and local persisted head.
- a15 signed challenge, exact transfer, receipt and verifier still work with mTLS; receipts alone do not prove that an origin enforced mTLS. Neither route intelligence nor the digital twin can authorize a request.
- Deployment: [operator notes](../../packaging/MTLS_DEPLOYMENT.md) and [separate service example](../../packaging/arf-fusion-mtls.service).

## Preregistered and measured

[Protocol](PROTOCOL.md), [lab](origin_lab.py), [raw observations](measured-origin.json), [lab output](lab.log), [export consistency check](verify_export.py). Runs used actual local TLS sockets, separate server/client processes, independently generated test credentials and bytewise cmp against original source files. Synthetic 8 MiB sparse mutation (seed 99001), historical ARF fb6f20c to ee56fa4 ZIP (776,283 target bytes) and TAR (6,041,600 target bytes). The latter are two formats of one release family, not two independent customer workloads. Reproduction needs the matching deterministic archive fixtures; SHA-256 identities in raw observations. Both fast and application-paced (configured 80 Mbps/40 ms prior, not a real WAN) profiles, two rounds and seeded randomization of arm-strategy order; three strategies (whole, window-reference, auto).

| Acceptance measurement | Result |
|---|---:|
| Exact target transfers (excluding warm seeds) | 72/72 |
| Warm seeds | 12/12 |
| Matched legacy/mTLS pairs with same layout, body bytes and request count | 36/36 |
| Admission outcomes matching preregistered expected code | 60/60 |
| Expected denials returning empty response body | 30/30 |
| Exported journal windows verified | 6/6 |
| Journal retention after 200 denial appends plus one initial policy event | 64 records; head sequence 201 |

Admission matrix includes enrolled control, CA-valid but unregistered leaf plus stolen token, wrong token with enrolled leaf, scope denial, overlapping keys, old keepalive before and after removal, new key control, rollback after restart and higher-generation recovery. Unit cases additionally cover missing/foreign certificate, conditional base scope, equal-generation conflict, ACL version mismatch, private-key permissions, audit failure, concurrency, retention and tampering. See [focused tests](unit.log).

Median paired wall delta hardened minus legacy: −3.471 ms; median ratio 0.97935; median server CPU delta +0.764 ms. Individual timing pairs vary widely. No speedup, statistical non-inferiority, tail-latency or throughput claim is justified. HTTP **body** counts do not include TLS handshake, certificate or framing bytes. Local 200-append journal microbenchmark: median 0.0192 ms; p95 0.0388 ms; not a disk durability or attack-load guarantee. Export check only verifies archived observations internally, not independent execution or externally anchored history.

## Limits and next promotion gates

- Trusted operator/directory, trusted clock and initial enrollment are assumptions. Losing/restoring/replacing the entire state DB may roll back its anchor; local complete rewrite cannot be disproved. External anchored backup and restore drills remain open. No CA-wide OCSP/CRL, automated PKI lifecycle, endpoint compromise detection or retroactive cancellation of already admitted responses. Client certificate authentication occurs during TLS handshake before the application server-pin comparison; bearer waits for pin validation. Certificate identity is not secret metadata. Readiness does not prove release authorization.
- Journal retention is bounded, not event rate or physical DB writes. Admission/TLS denial floods may cause availability pressure; independent abuse/load testing, quotas and operational procedures are required. Observed denial reasons do not identify an attacker and this is not universal MITM detection.
- No claim of new cryptography, certified security, commercial readiness or superior compression/route choice. Independent security audit, fuzzing, hash-locked dependency supply chain, supported Windows builds, external WAN pilot and independent consented workloads remain open. Prior a15 GitHub Actions run 50314338968 passed; a16 remote CI to be assessed separately. Route policy stays shadow-only until a real holdout meets gates.

## Local release validation and integrity

- Focused security suite: 9/9 passed in 8.126 s.
- Full regression: **206/206 passed in 114.205 s** ([log](regression.log)).
- Linux x86_64 CPython 3.12 wheel built, scope/native module and wheel RECORD hashes passed, installed into separate environment and exercised without compiler or checkout on CLI path (legacy transfer, receipts, hardened transfer, revocation and journal verification). [Smoke output](package/wheel-smoke.log).
- [CycloneDX SBOM](package/sbom.cdx.json) and [wheel/SBOM SHA-256](package/SHA256SUMS). SBOM covers the built package and observed dependencies; it does not constitute dependency hash-locking or an independent vulnerability audit.
- [Evidence SHA-256 inventory](EVIDENCE_SHA256SUMS). Checksums establish byte consistency, not third-party provenance.
