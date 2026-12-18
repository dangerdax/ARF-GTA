# a17 independently witnessed origin (controlled alpha)

This mode extends [mutual TLS deployment](MTLS_DEPLOYMENT.md) with a separate operator witness. It is **not** a certified or distributed security appliance. The newest signed approval, witness private key, pinned witness public key and origin identity must be retained outside the origin state's mutable trust domain. Protect the approval/config against rollback and removal (e.g. independently administered read-only provisioning; this example does not implement a remote verifier or hardware root). If a compromised operator replaces both state and external trust inputs, the guarantee is lost. Signing key is never needed by the origin. Use distinct keys per role.

## Initial enrollment (offline, never as a recovery shortcut)

1. On a trusted origin, prepare restrictive ACL/2, client CA, server cert/key and durable private path as in the mTLS guide. Do not start serving yet.
2. Run `arf-fusion security-state-init --security-state /private/origin.sqlite --acl /private/acl.json --audit-capacity 2048`. This refuses to replace a preexisting file. Or export a trusted, existing a16 state after stopping its service.
3. Run `arf-fusion security-export --security-state /private/origin.sqlite > state-export.json`. Transfer export and intended ACL through an independently authenticated administrative channel. Export discloses policy fingerprint and redacted journal; do not expose ACL/token hashes or export to untrusted users.
4. On separate trusted witness machine, generate its own key with `arf-fusion keygen --private witness.key --public witness.pub`. Review origin identity, ACL contents and trusted export. Issue:
   ```
   arf-fusion witness-sign --export state-export.json --acl approved-acl.json \
     --witness-key witness.key --origin-id origin-01 --enroll --output approval.json
   ```
   Store the latest approval and backup independently. Explicit enrollment is only for an initial trusted state, not a way to reset the log. No automatic trust on first use.
5. Supply the approval and independently pinned public key to origin. Verify:
   ```
   arf-fusion witness-check --security-state /private/origin.sqlite \
     --approval /trusted/approval.json --witness-public-key /trusted/witness.pub \
     --origin-id origin-01
   ```
   This verifies journal lineage and reports whether the **state** contains the approved policy, not whether a running server exposes data. Check remaining event budget.
6. Start the mTLS service with all prior hardened flags plus `--witness-approval /trusted/approval.json --witness-public-key /trusted/witness.pub --witness-origin-id origin-01`. All three required; never remove them to clear a failure. The current ACL file must exactly match signed generation and canonical fingerprint. Older mTLS deployments continue with explicit unwitnessed settings.

## Rotation, journal refresh and recovery

- Stop origin before exporting or replacing approval/ACL. Witness validates export against the **latest independently held** previous approval, and will not advance if its approved policy is not installed. Sign same ACL (refresh) or deliberate strictly higher generation (rotation) using `witness-sign --previous /trusted/latest.json` in place of `--enroll`; save as a new file, update the separately controlled latest-approval store, then replace the origin's approval and ACL atomically per file and restart. Failure between replacements denies startup rather than accepting mismatched policy. Operator must ensure no old running origin remains.
- Startup verification allows checkpoint itself, descendant retained hash or first retained predecessor. It forbids missing state, stale/forked state and unprovable pruned ancestry. A valid backup at or after the latest signed floor can be reused with **exact currently approved ACL**; new generation is applied on startup if needed. Do not blindly restore old snapshots or old witness approval; stop and investigate if no independently verifiable backup exists.
- a20 bounds security-journal reads before decoding stored JSON: at most the expected retained records plus one overflow check, a 512-byte event bound and a scoped 4096-byte SQLite row-length limit. A changed configured capacity, malformed checkpoint, oversized record or inconsistent retention denies witnessed admission. A journal storage failure can latch the service closed; stop it, preserve evidence, verify the latest external approval and restore only a verified backup before restarting. Never delete or truncate the state to clear the error. These logical bounds are not a guarantee against physical SQLite corruption, disk exhaustion or resource saturation; witnessed verification still scales with the retained journal size.
- The origin loads witness approval once at startup; changing its file while process runs has no effect. A controlled restart is mandatory for refresh or revocation. This sacrifices a16 live unsigned policy updates for stricter externally authorized policy.
- Witnessed denial journal samples one event per fixed reason per second per running process. To preserve the external floor, when the entire retention continuation budget is consumed it suppresses additional denial records until refreshed. Denials remain denied. In-process counts are observed, persisted, suppressed and storage failures; graceful CLI shutdown emits them. Counts are not crash durable and not exported as complete incident records. Monitor remaining event budget and refresh ahead of saturation. Actual journal write errors latch admission closed when encountered; sampling can delay observing a write failure. No claim of global DDoS defense, packet rate limiting, zero outage or complete logging. TLS handshakes and ACL reads still consume resources; deploy upstream resource controls and monitoring.

The signature binds exact ACL bytes canonically and the observed journal checkpoint. A malicious origin can present a rewritten *unanchored tail* or substitute a fresh untrusted export during improper initial enrollment. Witness review must rely on independently trusted collected evidence and latest approval; no remote attestation, threshold signing, external watchdog or automatic key rotation is supplied. Receipt verification is independent of origin witness enrollment.
