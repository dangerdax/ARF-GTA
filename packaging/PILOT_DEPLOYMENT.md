# a24 controlled witnessed pilot profile

This is an **opt-in, restricted engineering pilot**, not a production
certification. It does not downgrade the existing experimental modes or
automatically migrate them. Only launch on operator-controlled networks
with explicit authorization, upstream restrictions and independently managed
trust inputs. The legacy CLI and existing Docker recipe are not pilot defaults.

## 1. Prerequisites and startup

Install from the reviewed wheel and locked runtime dependencies as described
in [SUPPLY_CHAIN.md](SUPPLY_CHAIN.md). Follow [WITNESS_DEPLOYMENT.md](WITNESS_DEPLOYMENT.md)
for enrollment, independently retained approval and recovery. Provision a
server TLS certificate/key, client CA, ACL/2, initialized witnessed state,
and independently pinned witness approval, public key and origin identity.
Provision a distinct monitor TLS certificate/key from the client CA **without**
a release-data grant. Compute the monitor SPKI fingerprint via
`arf-fusion tls-spki monitor.pem` on the independently trusted certificate.

Use `--pilot --monitor-spki-sha256 MONITOR_PIN` in addition to the complete
witness and resource-guard flags. These two options are required together.
Startup refuses missing ACL, mTLS, witness or guard inputs; it refuses a
missing/unreadable store directory, permissive/multiply linked/symlink key,
ACL or state, unowned files or a non-private/unowned state directory. These
checks assume the operator controls all relevant parent directories and
stops concurrent writers; they are not protection against same-UID hostile
processes. Pin the monitor and server independently; do not derive trusted
pins from live untrusted connections. Prefer mode 0600 files owned by the
service UID, a 0700 state directory, and independently protected read-only
witness files. Pilot preflight does not prove every release or storage
device is healthy; signed transfer and receiver verification remain mandatory.

The `arf-fusion-pilot.service` example starts on loopback, with explicit
memory, task and file-descriptor bounds. Populate `/etc/arf-fusion/pilot.env`
with the non-secret `ARF_ORIGIN_ID` and `ARF_MONITOR_SPKI_SHA256`. Do not put
bearer credentials or private keys in environment variables. For a private
multi-host pilot, an explicitly reviewed bind address and
`--controlled-network` are required. Limit the firewall to enrolled test
hosts; do not expose a public endpoint. The example unit has not been run
under a real systemd service manager as part of this lab.

## 2. Readiness and monitoring

```sh
arf-fusion pilot-status --origin https://localhost:8443 \
  --ca /trusted/server-ca.pem --tls-spki-sha256 SERVER_PIN \
  --client-cert /private/monitor.pem --client-key /private/monitor.key \
  --min-witness-events 32
```

The new `/statusz` endpoint is disabled outside the explicit pilot mode. It
requires loopback source and the pinned TLS-authenticated monitor certificate
(in addition to the existing client CA). HTTP headers cannot supply the
monitor identity. Unpinned or nonloopback callers receive an empty 404.
It never accepts a bearer as monitor authentication, and monitor credentials
alone do not grant data access. A reverse proxy terminating mTLS is not
supported. A certificate that also has a separate data ACL grant would still
have data access; operators must keep the roles separate.

The probe performs full transactional witnessed verification via the same
ACL load as readiness. It returns bounded JSON with no release IDs,
credential hashes, certificate pins, paths or exception details; verified
remaining witness event budget, readiness, uptime, resource guard and audit
counters are exposed. It can report unready even after an audit failure
latches the data plane closed. Counters are snapshots taken under their
individual locks, not a single cross-subsystem atomic observation. The
current probe itself occupies a worker, and repeated probes consume resources.
Recommended polling interval: at least 15 seconds; tune for actual retention
and load. Probe can be shed when the worker/pending pool is saturated.
Do not assume successful readiness means a specific release is retrievable;
exercise a signed authorized transfer and unauthorized denial separately.

| Exit | Meaning | Operator action |
|---|---|---|
| 0 | ready and budget meets threshold | continue monitoring |
| 5 | ready but verified budget below chosen threshold | schedule independently witnessed refresh |
| 4 | unready, transport failure, or monitor denial | investigate outage/configuration; never disable witness |
| 2/3 | invalid configuration or identity/integrity failure | verify pins and reviewed configuration |

Alert on nonzero result, sustained rejection/deadline increases, audit
storage failures, unexpected restarts/counter resets and failed signed
transfer probes. Counters are process-local and reset at restart; denial
sampling is not durable incident logging. Zero remaining budget does not
grant new permission or automatically stop an otherwise valid transfer.
Choose a threshold proportionate to expected time until witness refresh.
There is no automatic alert delivery or restart/refresh orchestrator here.

## 3. Qualification gates

Use two independently controlled Linux hosts before customer traffic:
install by hash, enroll separate PKI and witness, run exact signed releases
and negative controls, baseline RTT/link and CPU/RSS/FD/thread use, test
disconnect/resume and compare strategies under real representative WAN.
Record p50/p95/p99 latency, throughput, exact byte integrity, audit/guard
counts, restart, retention, failure outcomes and recovery time. Run at least
24 hours with repeated fault drills and review disk reservations, CPU limits,
log retention, endpoint and OS vulnerability scans, certificate expiry,
disaster recovery and approval freshness. These are proposed pilot gates,
not results from a24. Do not claim zero downtime or production SLA.

Container: the existing Dockerfile remains an engineering recipe (default
is not witnessed pilot). For a container pilot, override its entrypoint to
`arf-fusion` and supply the full explicit pilot command and private mounts,
including separately managed witness files, a persistent private state
directory owned by container UID 10001 and read-only releases. Disable the
legacy container healthcheck and configure the pinned local probe inside
the container network namespace with its distinct private monitor key.
Do not bake private keys into any image. Apply explicit user, filesystem,
CPU/memory/PID/FD and network limits; image scanning and an actual build,
runtime and restart/recovery drill are mandatory before approval. This
environment had no Docker/Podman daemon, so no container build, vulnerability
scan or genuine multi-host/WAN qualification is asserted.

A failed gate blocks advancement; preserve evidence and quarantine rather
than resetting security state, weakening trust or retrying until a pass.

## a25 digest-pinned container candidate

The new [container pilot guide](CONTAINER_PILOT.md) describes a **separate**
strict image, fixed witnessed startup, minimal verified build context, numeric
nonroot UID, local pinned health probe, restricted runtime invocation, and
a CI-only isolated-network transfer/restart plus vulnerability-scan gate.
The legacy Dockerfile remains an engineering configuration and should not
be selected for a commercial pilot. Check the exact workflow outcome and
scan report rather than inferring approval from the existence of the recipe.
