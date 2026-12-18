# ARF-GTA Fusion 0.1.0a2 — engineering beta foundations

**Private engineering build, NOT an invited beta, GA or commercial release.**
The version is a provisional packaging identifier. The existing research model
and historical evidence remain separate. This sprint introduces a Linux wheel,
a scoped access policy, offline-root release key policy, larger artifact validation,
short load test, and scoped build inventory. Start with README_RELEASE_ALPHA.md
for historical context; this document describes the new controls.

## Install the engineering wheel

Validated on Linux x86_64 CPython 3.12. The wheel includes the native chunk splitter
and excludes benchmark and ephemeral test-PKI modules. It needs no compiler on
a compatible client. The runtime dependency versions are explicitly pinned in
requirements-release.lock (cryptography, cffi, pycparser); these are version
pins, not package hash pins. Dependencies must be sourced through a trusted
package repository or approved dependency wheelhouse. The sandbox used an isolated
virtual environment with **preinstalled host dependencies** due network restrictions,
not a clean bare-machine dependency install.

Obtain the wheel and checksum from a separately authenticated engineering channel.
The checksum file is **not a digital release signature**.

```sh
sha256sum -c SHA256SUMS
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install /trusted/arf_gta_fusion-0.1.0a2-cp312-cp312-linux_x86_64.whl
arf-fusion --version
arf-fusion --help
```

For an actual offline installation, place the product and the exact compatible
dependency wheels in an approved wheelhouse, and use
`python -m pip install --no-index --find-links /trusted/wheelhouse arf-gta-fusion==0.1.0a2`.
Do not reconstruct unsigned vendor wheels from installed files. The separate
Linux wheel is not compatible with Windows, macOS, non-x86_64 or other Python ABI
versions. CI matrix recipes exist but did not run remotely.

Build in a clean checkout:

```sh
python -m pip install -r requirements-build.lock -r requirements-release.lock
SOURCE_DATE_EPOCH=1797540000 CC=gcc LDSHARED='gcc -shared' \
  python -m pip wheel --no-deps --no-build-isolation --wheel-dir dist .
python packaging/check_wheel.py dist/*.whl
python packaging/sbom.py --wheel dist/*.whl --output dist/sbom.cdx.json
(cd dist && sha256sum *.whl sbom.cdx.json > SHA256SUMS)
```

Same-host clean repeat wheel builds matched bytes in the sandbox. This does not
establish cross-host or externally verified reproducibility.

## Operator quickstart (new ACL + root policy mode)

Keep the root private key offline. Keep each release-signing private key separate
from the TLS service. Use dedicated service account, owner-only client
credential files, private operator directories, and independently trusted
certificate and root public key distribution. Never publish software you do
not have rights to distribute. Commands below assume suitable TLS certificates
and trusted locations have already been prepared.

```sh
arf-fusion keygen --private offline-root.key --public root.pub
arf-fusion keygen --private release-signing.key --public release-signing.pub
arf-fusion issue-trust --root-key offline-root.key --project my-product \
  --generation 1 --allow-key release-signing.pub --output trust-1.json
arf-fusion publish authorized-app.bin --root releases --project my-product \
  --version 1 --signing-key release-signing.key > release-1.json
arf-fusion token-new --output client-1.token
```

The last command writes a new 256-bit random token to an owner-only file, and
prints its SHA-256 hash. Store only the hash in the server ACL. This is an
example schema (substitute real hash, release ID, future expiry in UTC Unix
seconds, never the plaintext token):

```json
{
  "schema": "arf-acl/1",
  "generation": 1,
  "clients": [
    {
      "id": "customer-1",
      "token_sha256": "<64 lowercase hex from token-new>",
      "release_ids": ["<immutable ID from publish result>"],
      "expires": 1800000000,
      "concurrency": 2,
      "requests_per_minute": 600
    }
  ]
}
```

Set expiry deliberately; do not copy the example value without checking it.
Write the file under an operator-owned directory, chmod 600 (or 640 for the
dedicated service group), and atomically replace it on each update with a
strictly higher generation. Multiple clients can have different release IDs.
The ACL denies unlisted IDs before reading the stored manifest; absence,
corruption, generation conflict, and revoked/expired credentials deny access.
Rate and concurrency limits are in-process; restarted services reset the
token bucket and the in-memory observed ACL generation. Already active
responses are allowed to finish. The ACL is **not** a tenant-isolated storage or
multi-service identity platform.

```sh
unset ARF_RELEASE_TOKEN
arf-fusion serve --root releases --acl acl.json \
  --cert /secure/server.pem --tls-key /secure/server.key
arf-fusion health --origin https://localhost:8443 --ca /secure/ca.pem
```

Use independent authenticated delivery of root.pub, trust-1.json, its exact
generation pin, release-signing.pub, and the release-1.json identity. In a
separate client shell, use actual trusted values replacing the placeholders:

```sh
arf-fusion get installed-app.bin --origin https://localhost:8443 \
  --ca /trusted/ca.pem --token-file /private/client-1.token \
  --root-public-key /trusted/root.pub --trust-policy /trusted/trust-1.json \
  --policy-generation 1 --public-key /trusted/release-signing.pub \
  --release-id RELEASE_ID --sha256 ARTIFACT_SHA256 --project my-product \
  --version 1 --state /private/client-state
```

The client pins the root mode for the project in its private SQLite state.
It stores accepted policy generations and current artifact version under the
root+project authority, so signing-key rotation cannot reset the version
floor. A higher authenticated policy can remove a key or list zero keys
(emergency deny-all). Verified policy generation is recorded even if a
subsequent download is denied. Existing output is not replaced on rejection.

### Key/credential incident drill

1. Issue a higher-generation policy with the offline root, omitting the
   compromised signer (or temporarily allow none). Independently distribute
   the new policy and exact expected generation pin. Do not rely on a
   potentially compromised origin to deliver current trust information.
2. Generate a new release-signing key, issue a higher-generation policy,
   publish a higher numeric artifact version, and distribute trusted pins.
3. Replace ACL atomically with a higher generation, delete compromised
   credential hash or replace with newly generated credential, restrict to
   appropriate immutable release IDs. Abort outstanding transfers and
   restart affected service if immediate active-response termination is
   required. Preserve updated ACL and private client state.
4. Review logs, stop distribution where trust cannot be established, verify
   final artifacts from an independent source, and document incident/recovery.

The root policy is an explicit pinned/offline policy **not TUF**: there is
no online signed freshness discovery, threshold root signatures, root
rotation/recovery, key compromise certification, or protected monotonic
storage against local administrator tampering. Time and trusted independent
policy delivery are security assumptions. An older policy cannot be rejected
by a client that has never observed a newer one unless the trusted generation
pin is current. Legacy single-token/pinned-signer mode is retained for old
controlled tests; root mode and legacy cannot be silently mixed for a
project in existing state. Use an explicit reviewed migration plan; do not
delete state to evade rollback protection.

## Operator deployment

- Existing HTTPS service binds loopback by default. Non-loopback CLI binding
  explicitly requires ACL and controlled-network flag. No plaintext mode.
- package recipes: packaging/Dockerfile and packaging/arf-fusion.service.
  They are examples for review; no Docker/Podman in sandbox and neither
  container nor systemd deployment was exercised. Mount release storage,
  configuration and TLS secrets read-only. Configure a TLS certificate with
  localhost SAN for the local readiness check. Restrict ingress, run as
  dedicated non-root account, isolate tenants by service and OS user. Use
  separate publisher process/user, and keep signing key out of online service.
- Readiness is local HTTPS only: checks release root and current ACL validity,
  not whole origin integrity, telemetry, or external network.
- Runtime exit codes: 2 configuration/usage, 3 rejected integrity/authorization,
  4 IO/transport failure. Detailed operational metrics/logging, signed release
  pipeline, secret management, revocation propagation and full recovery tests
  are outstanding.
- Large zero regions in newly written immutable/whole files can be stored as
  sparse holes without changing signed bytes. The inventory may reuse exactly
  verified all-zero native boundary and digest results; whole artifact hashing
  and exact verification remain mandatory. Arbitrary data may require the
  full logical disk size plus previous file/partial/cache. Do not use sparse
  capacity measurements to size worst-case disk storage or WAN performance.
- Research-comparator result limits: the production HTTPS layer is not yet
  using the research compression negotiation. The real release-pair research
  results are published separately from the HTTPS product capacity data.

See validation/2026-12-17/fusion-beta-foundations/ for raw tests, benchmark
boundaries, SBOM, checksums and evidence. This work does not establish a
rights grant, certified security, customer acceptance, paid pilot, or general
performance superiority.
