# a23: independently witnessed offline recovery

Engineering candidate, not a production certification. Inherits a22's exact
hash-locked dependency qualification, same-host reproducible wheel gate and
a21's transactional streaming journal verifier. The recovery implementation
requires a private operator-controlled filesystem and stopped writers. It
does not implement autonomous failover, distributed consensus, backup
replication or independently authenticated builder attestation.

## Controlled lab evidence

Run `python -m unittest discover -s tests -p test_a23_recovery.py -v`
for the 12 focused tests (actual TLS, journal state and crash-WAL controls).
Run `python validation/a23/soak_recovery.py /tmp/a23-soak.json` to repeat
the two-phase test. The recorded result is one local Linux run, eight
client workers, 256 KiB deterministic artifact and a 2048-record retained
journal. Each phase lasts 60 seconds; legitimate and unauthorized requests
alternate per worker. A stopped origin is externally re-witnessed, backed up,
the stale backup is rejected, the complete source database set is quarantined,
the approved backup is restored to a new file and the origin restarts.
A successful authorized control after restart ends the recovery timer.

| Metric | Before recovery | After recovery |
|---|---:|---:|
| Total mixed requests | 5071 | 5197 |
| Byte-exact legitimate | 2534 | 2599 |
| Unauthorized denied | 2537 | 2598 |
| Incorrect outcomes | 0 | 0 |
| p95 request latency, ms | 121.58 | 119.03 |
| Audit storage failures | 0 | 0 |

0.8194 s controlled local stop/refresh/backup/stale-refusal/restore/restart
and first successful transfer. Both candidate hashes matched, logical export
was exact and the source preserved. This is not a cold machine recovery,
WAN test, zero downtime claim, or service-level objective. Ephemeral witness
keys and test credentials are not included. Sampled denials remain
in-memory counters, not complete durable incident logs.

`local-build-evidence.json` documents the clean twice-built and verified
CPython 3.12 Linux wheel (unsigned local evidence; source-ref labels local
reconstructed source rather than asserting a remote commit identity).
See the [witness deployment guide](../../packaging/WITNESS_DEPLOYMENT.md)
for exact operators' responsibilities and residual risks.
