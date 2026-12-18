# a25 — restricted container qualification candidate

Use only the separately staged `Dockerfile.pilot` in this guide. The older
Dockerfile is a legacy engineering image, not the strict pilot. Do not use
this recipe to publish an unrestricted origin. The fixed pilot entrypoint
requires explicit controlled-network acknowledgement, independently pinned
server and monitor identities, full mTLS/ACL/2/witness state, and resource
guard. Commands with extra arguments refuse to start. A container operator
can override ENTRYPOINT; this is not protection from an administrator who
intentionally bypasses the documented deployment.

## Build by identity

The input lock records the observed official Python 3.12-slim index and
Linux/amd64 child manifest digest. The index response content digest was
checked against the returned digest; the child digest was selected from
that index. Docker resolves the pinned child content during build. The
scanner release asset SHA-256 was obtained from its official GitHub release
metadata. Neither is an independent publisher signature or security
certification. Pin updates require separate review and requalification.

Follow the hash-locked build in [SUPPLY_CHAIN.md](SUPPLY_CHAIN.md) first,
with a CPython 3.12 Linux x86_64 build environment and exact reviewed
dependency wheelhouse. Then create a new, empty context:

```sh
python packaging/container_gate.py \
  --wheelhouse /path/verified-wheelhouse \
  --release /path/reproducible-release \
  --context /path/new-pilot-context \
  --evidence /path/pilot-context.json

docker build --platform linux/amd64 --network none \
  -t arf-pilot:reviewed /path/new-pilot-context
```

The context gate revalidates the complete build record, source/recipe
digests, chosen dependency wheels and exact release lock. The resulting
context contains only five runtime/release wheels, two lockfiles,
Dockerfile and fixed startup script. Build tools and inputs are not copied
from the install stage into the final image; only the installed venv is
copied, plus the fixed entrypoint. Both FROM references are digest-pinned;
RUN steps explicitly disable build networking. No private keys, datasets,
ACL records, application source checkout or witness signing material are
staged. The underlying pinned base contains its own OS packages and
Python tooling. Same-host reproducibility of the wheel does **not** imply
byte-identical OCI image builds.

## Operator-controlled launch

Create a dedicated internal test network on the controlled host. Bind mount
only the following individually provisioned directories:

| Host directory | Container target | Mode |
|---|---|---|
| release store | /srv/releases | read-only |
| server PEM/key, ACL/2, client-ca.pem | /run/fusion/origin | read-only |
| latest approval.json and witness.pub | /run/fusion/witness | read-only |
| durable origin.sqlite directory | /var/lib/arf-fusion-security | read-write |
| monitor.pem, monitor.key, server-ca.pem | /run/fusion/monitor | read-only |

Origin paths must use service-owned 0600 key/ACL/state files; private state
directory 0700, numeric UID/GID 10001. Do not copy private witness signing
keys or release signing keys to the image or origin. Provision independent
external approval retention and backups. The witness mount is read-only
from the origin's perspective, not proof that an administrator cannot
replace it. The monitor certificate is distinct from all data grants.
Use these non-secret environment settings (no bearer credentials in env):
`ARF_CONTROLLED_NETWORK=1`, `ARF_ORIGIN_ID`,
`ARF_MONITOR_SPKI_SHA256`, `ARF_SERVER_SPKI_SHA256`. Pins must come from
trusted provisioned identities. The origin binds inside the container on
8443; do not publish it to public interfaces.

Example runtime flags (review per workload):

```sh
docker network create --internal arf-pilot-net
docker run --name arf-origin --network arf-pilot-net \
  --read-only --cap-drop ALL --security-opt no-new-privileges \
  --pids-limit 64 --memory 512m --cpus 2 --ulimit nofile=256:256 \
  --tmpfs /tmp:rw,nosuid,nodev,noexec,size=64m \
  --env-file /private/pilot.env \
  --mount type=bind,source=/private/origin,target=/run/fusion/origin,readonly \
  --mount type=bind,source=/private/witness,target=/run/fusion/witness,readonly \
  --mount type=bind,source=/private/monitor,target=/run/fusion/monitor,readonly \
  --mount type=bind,source=/private/state,target=/var/lib/arf-fusion-security \
  --mount type=bind,source=/private/releases,target=/srv/releases,readonly \
  arf-pilot:reviewed
```

This does not guarantee a secure container host. Validate cgroup enforcement,
network rules, mount ownership, backup/recovery, image identity, OS patching,
monitoring and independent trust administration. The healthcheck runs inside
the origin and pins both TLS ends, checks operational readiness and uses a
zero minimum budget threshold to avoid misleading restart loops. Separately
poll the same pinned pilot-status with an operational positive budget
threshold; alert and arrange independently witnessed refresh, not automatic
re-enrollment. The image uses SIGINT on stop for orderly CLI shutdown.

## CI gate and evidence

The existing engineering workflow includes a separate Linux Docker job:
rebuild locked wheels, stage the nine-file context, build the pinned image,
export its exact image tar for scanning, and orchestrate two isolated Docker
network namespaces (origin/client) on one host. Tests require read-only
rootfs, no privilege escalation, no host port publication, resource limits,
internal network, startup refusal without required settings, pinned local
status, exact signed transfer, wrong bearer/peer/no-client-certificate
denial, no unauthorized output, remote status rejection and persistent
restart verification. All credentials are ephemeral fixtures; no real
customer data or endpoints. This does not establish real physical
multi-host WAN operation.

The vulnerability gate verifies the Trivy release archive SHA-256, scans the
exact local image archive for HIGH and CRITICAL findings, preserves the
report and scanner metadata where available, and fails on findings or scan
failure. No ignore-unfixed or exception policy is enabled. A report with
zero matching findings does not establish absence of unknown vulnerabilities
or replace independent review. A failed or missing gate blocks advancement;
investigate and remediate, never lower the severity threshold to force a
green result. No container was built in the local executor because no
Docker engine was present; only the remote job can establish its result.

For commercial acceptance, require actual remote CI evidence, separately
administered trust, real customer-authorized WAN, long-duration qualification
with controlled witness refresh and external security assessment.
