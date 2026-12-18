# a24 controlled commercial-pilot qualification

Inherits a23 witnessed recovery, a22 reviewed dependency locks and
reproducible wheel gate, and a21 transactional streaming verification.
The explicit pilot profile fails startup when required security settings
or private path checks are absent. It adds a bounded local TLS monitor
protected by a separately pinned monitor certificate, not a public metrics
endpoint. See [PILOT_DEPLOYMENT.md](../../packaging/PILOT_DEPLOYMENT.md).

## Focused and installed qualification

`python -m unittest discover -s tests -p test_a24_pilot.py -v`: 11 focused
tests passed. Tests cover missing profile inputs, permissions/store preflight,
authenticated monitoring with no secret fields, forged-header denial,
monitor/data-plane separation, disabled endpoint, simulated nonloopback
source, witness budget warning, corruption and latched audit failure,
bounded status parsing and CLI exit codes.
The fresh hash-locked installed wheel smoke verifies strict pilot status
and data-plane separation, plus all prior installed recovery and delivery
controls. Both same-host clean builds matched; the attached local build
record is unsigned. Source ref identifies reconstructed local source.

## Three-minute separate-process endurance

Run `python validation/a24/pilot_endurance.py /tmp/a24-endurance.json` on
Linux with /proc accessible. One measured local run, separate origin and
client processes on the same machine, 8 client workers, deterministic
256 KiB artifact, 2048 retained journal records; each worker alternates a
correct and incorrect bearer. 180.108 s, 19,849 requests, of which 9,924
authorized exact and 9,925 unauthorized denied. No incorrect outcomes,
no audit storage failures, 11 periodic successful monitor samples, no failed
monitor samples. p50/p95/p99 mixed request latency 70.56/90.19/117.77 ms.
Final witness budget after extra controls: 1868. No guard deadline
expirations or overload rejections observed for this workload.
This is not a saturation benchmark; status itself occupies a worker.

| Resource | Before | After drain |
|---|---:|---:|
| FD count | 7 | 7 |
| Threads | 2 | 2 |
| RSS KiB | 31068 | 37516 |

All predeclared gates passed: no incorrect request/probe outcomes or audit
failures, FD growth <=2, thread growth <=1, RSS growth <=32 MiB, at most one
active lease during final probe. One short run cannot establish leak absence;
allocator/paging behavior and independent host load may vary. These are
loopback results, not SLA or multi-host WAN measurements.

## Local shaped-link signed transfer controls

Run `python validation/a24/shaped_link.py /tmp/a24-shaped.json`. TLS is
end-to-end through a local ciphertext-only TCP relay with artificial
4 ms per received chunk plus 2 MiB/s per-direction pacing, max 64 KiB chunk.
No real WAN, accurate RTT distribution, packet-loss or shared-link
contention is emulated. Three matched whole and whole-Zstd deliveries,
alternating order, 4 MiB deterministic half-incompressible/half-repetitive
artifact, cold outputs, explicit signed root policy and pinned mTLS.
All six exact. Median whole 2.4274 s with 4,195,719 HTTP body bytes;
median whole-Zstd 1.2935 s with 2,098,824 bytes. Approximately 50% less
HTTP body data and 47% shorter median elapsed time for this workload.
This demonstrates ordinary compression under this synthetic constraint;
not proof of a universal win, autonomous route selection or protocol novelty.
Repeat against actual representative customer data and real WAN.

## Deployment boundary

No Docker/Podman engine was available for container build/run or scanning.
The isolated environment did not permit creation of network interfaces for
netem. systemd-analyze verify succeeded on a temporary copy of the pilot
unit with the ExecStart executable path substituted to the locally installed
wheel; no actual systemd service launch was performed. The legacy container
default remains an engineering configuration, not pilot-safe.
Use independent trust administration, real host deployment, 24h+ endurance,
security review, image/OS scanning, external operational monitoring and
customer-authorized WAN tests before wider release.
