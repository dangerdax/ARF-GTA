# Adaptive Relay Fabric a17 — independently witnessed origin admission

**Controlled engineering alpha — December 18, 2026.** Prior a16 remote GitHub Actions run 50317663852 passed. This checkpoint closes a defined rollback threat under separate operator trust, not every form of endpoint compromise. No live route override, no original v0.3 protocol change, and no security certification.

## Implemented

- Separate Ed25519 witness approval (standard RFC 8032 primitive, not novel crypto) binds origin identifier, witness key identity, observed policy generation/fingerprint, retained journal head/capacity and exact approved ACL generation/fingerprint. Witness key stays offline; only public key and independently retained latest signed approval are provisioned on origin.
- Startup validates actual retained journal lineage, refuses to create missing state in witness mode, and rejects stale/forked state, pruned proof, wrong origin/key/signature, and unapproved ACL—including higher generation and conflict at equal generation. Exact approved ACL is checked for every admission; valid witness-certified next generation can be installed on controlled restart.
- Offline initialization/export/sign/check commands, [operator deployment and recovery procedure](../../packaging/WITNESS_DEPLOYMENT.md), separate explicit witnessed mode; backwards compatibility with unwitnessed a16 mTLS and legacy mode.
- Fixed-code rate-sampled denial journal (one attempted durable record per reason per second in witnessed process), with capacity guard that preserves proof of independent floor and counters for observed/persisted/suppressed/storage failures. Fail-closed on encountered storage errors. No automatic security/route policy updates.

## Evidence

[Preregistered protocol](PROTOCOL.md), [focused tests](unit.log), [regression](regression.log), [first lab run](initial-measured-witness.json), [replication with signed fixture approval and audit export](measured-witness.json), [lab source](witness_lab.py), [export verifier](verify_export.py), [export results](export-check.log).

| Acceptance | Result |
|---|---:|
| Focused tests | 13/13 |
| Full regression | 219/219 |
| Single-bit signed approval mutations denied after fix | 1,000/1,000 per test invocation |
| Unauthorized local TLS requests returned 401 + empty body | 800/800 per lab run |
| Exact controls (40 concurrent + 12 serial) | 52/52 per run |
| Successful stop/restarts | 4/4 per run |
| Witnessed continuation proofs retained | 2/2 per run |
| Unwitnessed comparison floors still verifiable after journal rollover | 0/2 per run |
| Durable denial records: local-only comparison | 400 |
| Durable denial records: witnessed mode | 3 |
| Denials explicitly counted suppressed in witnessed mode | 397 |

Both runs reproduced the counts above. Synthetic 256 KiB fixed-seed artifact and historical ARF ee56fa4 ZIP (776,283 bytes; fixture identity in raw results), one local-only a16-style mTLS arm and one witnessed arm each, alternate order between cases. Controlled 200 wrong bearer requests and ten legitimate interleaved controls per arm, eight concurrent workers. Three serial exact controls per arm, independent cmp before and after restart. Actual TLS loopback; no external targets or real WAN. No timing or throughput superiority claim; raw timings include client and server in a single process. Journal capacity 64; baseline unwitnessed logs retain only last 64 out of 201 events and cannot prove initial independent floor. Witnessed arms retain floor with 62 and 63 continuation events remaining. 400 to 3 durable denial writes reduction is 99.25% **because 397 events are intentionally sampled/suppressed**, not a claim of superior data compression, full incident logs or DDoS prevention.

Mutation testing found a real representation issue: an equivalent uppercase signature hex variant could validate with the same signature bytes, changing the approval envelope digest. Enforced canonical lowercase encoding before signature verification. [Initial failing test log](initial-mutation-failure.log) retained; final fixed test passed. This was an encoding identity issue, not an Ed25519 break or proven authentication bypass.

Replication includes fixture public keys, signed approvals and redacted exports. The offline verifier checks signatures, local hash-chain lineage, counts and expected status/length; recorded bytewise checks were actually executed by lab, not independently rerun by verifier. Fixture public keys are intentionally not real trust credentials.

## Package and deployment status

Linux x86_64 CPython 3.12 wheel built, wheel RECORD/scope checked, installed outside checkout and compiler-free CLI exercised for prior signed transfer/receipt/mTLS and new offline witnessed enrollment, live unsigned policy denial, checkpoint inspection and missing-database refusal. [Smoke log](package/wheel-smoke.log), [SBOM](package/sbom.cdx.json), [wheel/SBOM checksums](package/SHA256SUMS). Full local regression 219 tests in 105.475 s. [Evidence checksums](EVIDENCE_SHA256SUMS). No dependency hash-lock or production audit claim.

## Boundary and next gates

Separate trust is mandatory: operator must protect the current latest approval/public key/origin identity independently and keep private witness key separate; rollback or substitution of all trusted configuration or signing by an untrustworthy administrator is outside guarantee. Approval is pinned at process startup, so old process must be stopped before rotation or refresh; no automatic hot reload. State loss without trusted compatible backup fails closed rather than magically recovering. Unanchored journal suffix may still be rewritten, no remote attestation or immutable ledger. Sampled denial totals are in memory, not crash durable; sampling delays observing a disk write error, TLS and ACL CPU costs remain and bounded audit budget requires monitoring/refresh. Public operational response and independent protection of newest approval still unimplemented. Further checks: independent cryptographic/security audit, externally controlled storage/remote witness and backup drills, resource exhaustion and transport parser fuzzing, dependency hashes, Windows build, real WAN/customer data, proof of route benefit and no live route override until go gates. No “bulletproof” guarantee.
