# Release alpha validation — 2026-12-17

Historical research baseline retained: 71 regression tests; final repository suite 85 passing (14 new alpha tests). CLI smoke passed from key generation through published/downloaded exact file. See regression.txt and cli-smoke.txt.

## 1 GiB capacity and policy experiment

Separate processes, real authenticated HTTPS on local loopback. Deterministic pseudo-random pair with four 16 KiB in-place edits. Exact independent cmp oracle passed on all six successful transfers. Cache object quota zero; previous output used for delta. HTTP body bytes include manifest but exclude request headers and TCP/TLS framing. Direct control uses the same immutable signature and whole hash verification, not conventional optimized delta or compression.

| Run | Body bytes | Client wall s | Client CPU s | Peak RSS MiB | HTTP requests |
|---|---:|---:|---:|---:|---:|
| Initial cold | 1,073,900,656 | 11.621 | 6.192 | 59.90 | 149 |
| Initial sparse update | 4,353,136 | 14.754 | 11.191 | 67.28 | 5 |
| Initial direct control | 1,073,900,656 | 1.944 | 1.785 | 32.37 | 2 |
| Revised cold | 1,073,900,656 | 1.937 | 1.648 | 32.37 | 2 |
| Revised sparse update | 4,353,136 | 3.980 | 3.654 | 34.88 | 5 |
| Revised direct control | 1,073,900,656 | 2.555 | 1.984 | 32.37 | 2 |

Revised sparse update reduces response body bytes by 99.594643% relative to the full HTTPS control. The initial full dual-layout scan was avoidable: the revised policy bypasses chunk planning for no-cache cold downloads with no prior/partial file, and uses an early exit after the fixed scan where estimated missing bytes are <=1% (not resumed). Both policies reconstruct identical bytes.

Observed revised sparse-update time and CPU are lower than the original iteration but still above the whole HTTPS control on local loopback. The revised run overlapped other sandbox test activity, so timing is indicative, not a controlled repeated ablation. No performance release gate is satisfied by a single synthetic update. Repeat isolated trials, compare same-security optimized delta/Zstd, real licensed artifacts and WAN conditions before commercial claims.

Peak RSS of revised publisher v1: 56.97 MiB; publisher v2: 56.98 MiB; server (aggregate run): 31.20 MiB. Linux process max RSS includes interpreter/runtime. Metadata scales with chunk counts. No 10/50 GiB claim.

A preceding failed attempt on a 4.9 GiB tmpfs exhausted disk space after publishing the two 1 GiB versions; no completed result was recorded. The reproducible successful run used TMPDIR on the larger workspace filesystem. An injected ENOSPC on partial-file fsync subsequently passed preservation and recovery tests; this is not a comprehensive disk-full matrix.

CLI smoke reproduction: PYTHONPATH=. python validation/2026-12-17/fusion-release-alpha/cli-smoke.py. Ephemeral credentials generated at runtime; no real private keys stored.

## Next gates

1. Full key lifecycle and authorization design (rotation/revocation, expiry/rollback recovery; consider TUF).
2. Produce clean Linux package/container, resource controls, full build lock/SBOM/CI and Windows validation.
3. Matched real-artifact and WAN evaluation, 10/50 GiB tiers, load/soak/fuzz/sanitizer tests.
4. Complete independent security review, distribution rights and pilot operating agreement before public deployment.
