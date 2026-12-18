# Adaptive Relay Fabric a18 — bounded connection lifecycle and resource recovery

**Controlled engineering alpha — December 18, 2026.** Prior a17 remote GitHub Actions run 50320122182 passed. This release protects bounded local resource lifecycles; it is not a general denial-of-service mitigation appliance or production-security certification. No live route override, no change to original v0.3 protocol, client verification, signed receipts or independently witnessed ACL authority.

## Implemented

- Explicit opt-in `--resource-guard`: fixed existing worker cap plus capped pending TLS/header leases, one centralized monotonic deadline watchdog per server, deadline for each handshake/header/response (including keepalive idle in header phase), maximum requests per connection. Watchdog shuts down the socket without owning descriptor close; workers release leases on all exit paths. No unbounded queue or timer per request. Pending cap protects already-admitted work but does not guarantee a new legitimate connection during saturation.
- Narrow HTTP/1.1 direct-origin GET profile: strict CRLF, bounded start/field lines, aggregate head and count, distinct fields, Host required, no transfer coding/body/Expect/obs-fold; reject ambiguous input with empty 400/431 if able, close on deadline. Based on RFC 9112 framing concerns, intentionally more restrictive than general HTTP. No claims about arbitrary intermediary/proxy or HTTP/2 behavior.
- Nonblocking file opens with no-follow and regular-file/size checks for local immutable metadata/artifact files, so FIFO replacement fails instead of indefinitely waiting before fstat. Trusted release directory assumption remains.
- Fixed-name process-only resource counters, no credentials or client identifiers, no per-malformed-head database audit writes. Current security events still use previously configured mTLS/witness journal.
- [Reviewed deployment and rollout instructions](../../packaging/RESOURCE_GUARD_DEPLOYMENT.md); guard is opt-in, no automatic relaxation of trust controls.

## Local validation

[Preregistered protocol](PROTOCOL.md); [focused tests](unit.log); [full regression](regression.log); [bounded actual TLS lab](resource_lab.py), [raw](measured-resource.json), [log](lab.log), [offline consistency verifier](verify_export.py), [verification results](export-check.log).

| Gate | Result |
|---|---:|
| Focused tests | 16/16 |
| Full regression | 235/235 |
| Seeded parser perturbations safely parsed within bounds or rejected | 1,500 |
| Local TLS matched rounds | 8/8 |
| Exact bytewise controls | 24/24 |
| Wrong bearer controls returned empty 401 | 8/8 |
| Stalled socket observations | 32 |
| Guarded header rounds with all workers recovered during finite drip | 4/4 |
| Unguarded header rounds with two workers still occupied after drip | 4/4 |
| Guard handshake + header deadline expirations | 8 + 8 |
| Guarded lab max pending cap / worker cap | 2 / 4 |

Actual local TLS, synthetic 256 KiB fixed-seed target and historical ARF ee56fa4 ZIP (776,283 bytes; SHA identities in raw); two trials per arm per case, order switched between cases. Two incomplete TLS sockets and two authenticated incomplete header sockets per round. Ten finite 120 ms drip intervals (about 1.2 seconds). Three exact independent cmp controls and one wrong bearer control per round. Legacy comparison is the same a18 witnessed server, guard disabled, 2 s inactivity timeout. Guarded comparison has 0.5 s absolute handshake/header deadlines and same socket timeout. Recovery time is sampled by test-only inspection of the same semaphore; header result is observed at the next 120 ms sampling boundary. No external traffic.

| Median observed worker recovery | Unguarded | Guarded |
|---|---:|---:|
| Incomplete TLS handshake | 2.006 s | 0.506 s |
| Dripping HTTP header | 3.220 s | 0.613 s |

These are configured deadline and behavior comparisons, not packet-level timing, throughput, WAN, production capacity or general DDoS performance. Focused actual TLS tests also confirm an already-admitted response completes despite saturation of pending pool, connection cap closes on request count, an unread 16 MiB response is interrupted and returns worker slot, next range retrieval correct, and a corrupt FIFO manifest/artifact fails with 503 without blocking. Stubbed slow-backend test shows watchdog closes the socket while Python work may still finish later. A guarded response deadline can intentionally interrupt legitimate slow/large transfers. Tune from real deployment data, not these artificial timers.

## Package verification and reproducibility

Full local regression passed 235 tests in 114.773 s. Linux x86_64 CPython 3.12 wheel built; native module, RECORD and scope verified. Compiler-free installed CLI smoke exercised previous signed release strategies, receipts, mTLS, witness and new resource guard (stalled handshake, ambiguous empty rejection, readiness, exact download). [Default smoke](package/wheel-smoke.log), [SBOM](package/sbom.cdx.json), [default wheel/SBOM SHA-256](package/SHA256SUMS).

A separate [clean-build experiment](repro_wheel.py) used CPython 3.12.16/GCC 14.2.0, same host/toolchain, independent clean source directories and fixed SOURCE_DATE_EPOCH. Default builds **did not** reproduce byte-for-byte; differing members were native .so and RECORD. With explicit `CFLAGS=-g0` (omit debug info) two clean wheels were identical and a third clean build matched their SHA-256 `e96cb197988d24186fd969821544f6b2d5cd54a738cf85bf57f87e59cbfb31f7`. [Raw evidence](repro-build.json), [build log](repro-build.log), [third build](package/reproducible/build.log). Reproducibility scope is this same host/compiler/dependency set, not independent machines/platforms or hash-locked dependencies. Preserve ordinary default wheel as a labeled comparison; the no-debug engineering candidate is not a debug-symbol-containing artifact. CI default recipe remains unchanged until independent reproduction. No claim that debug info was independently diagnosed as the sole possible cause; the tested flag changed the outcome. The third no-debug build also passed wheel scope/RECORD, fresh installed CLI smoke, and generated its own SBOM and SHA-256 inventory: [smoke](package/reproducible/smoke.log), [SBOM](package/reproducible/sbom.cdx.json), [checksums](package/reproducible/SHA256SUMS). Both tested variants are labeled in the evidence archive.

## Boundaries and next gates

A stalled or expired socket is shut down, but blocking disk, SQLite or Python CPU operations may retain workers; configured timers do not replace process-level quotas. No new-client fairness, global packet rate limit, upstream protection, complete telemetry, full HTTP parser/fuzz certification, full memory allocation cap, or independent security audit. Counters process-local and non-durable. Existing witness external latest-approval protection, backup/restore trust and sampled-audit limitations unchanged. Need real WAN, independent release families/customer data, workload-specific size/deadline tuning, upstream saturation and OS quotas, dependency hash locking, independent builds/security review, Windows support, and proven route value before live policy. [Evidence SHA-256 inventory](EVIDENCE_SHA256SUMS).
