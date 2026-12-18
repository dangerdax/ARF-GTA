# a25 qualification evidence — restricted container candidate

a24 remote CI passed Python 3.11, 3.12 and 3.13. a25 adds a separate,
digest-pinned Linux/amd64 pilot image, fixed witnessed entrypoint and
pinned local monitor, exact nine-file build context, and a remote Docker
runtime/vulnerability gate. It does not silently switch the legacy image
or publish a service. See [CONTAINER_PILOT.md](../../packaging/CONTAINER_PILOT.md).

## Local qualification

Ten focused container-gate tests passed: pinned base and scanner lock drift,
exact minimal staging, existing target refusal, modified wheel refusal,
CPython ABI selection, network certificate SAN, strict fixed entrypoint
and pinned local health probe. The actual staged candidate context
(`container-context-evidence.json`) was verified from the reproducible
wheel and complete reviewed dependency wheelhouse. It has only Dockerfile,
fixed entrypoint, two lockfiles and five wheels. No credentials, source
checkout, data or build wheels are included. Both clean local wheel builds
matched byte-for-byte. The record is unsigned; the source ref identifies
a reconstructed local source rather than a remote commit.

Docker build/run and Trivy evaluation cannot be executed locally because
no Docker engine is available. The new PR CI job must build the exact
pinned image, run isolated-network controls and scan the image archive
without ignoring unfixed HIGH/CRITICAL findings. An actual scan result,
not a configured gate, is required. The official registry index response
was SHA-256 verified against its Docker-Content-Digest header and the
Linux/amd64 digest selected from it; child retrieval/OCI runtime remains
remote. Scanner artifact digest is official release metadata, not
independent publisher signature. For design references see
[Docker build input pinning](https://docs.docker.com/build/building/reproducible-builds/)
and [Trivy image tar scanning](https://trivy.dev/docs/latest/guide/references/configuration/cli/trivy_image/).

## Extended endurance

Run `python validation/a25/extended_endurance.py /tmp/a25.json --seconds 300`
in a Linux environment with /proc. A single witnessed epoch accepts 180–1800
seconds; this bound avoids claiming continuous 24h qualification without
controlled witness refresh. The harness uses fixed-size integer latency
histograms (1 ms upper buckets clipped at 60,000 ms with an overflow gate)
rather than storing every request. The 300-second result observed 31,950
mixed requests, 15,975 authorized & byte-exact, 15,975 unauthorized denied,
zero incorrect outcomes, 19 successful periodic probes, zero failed probes.
The separate origin process had a full 2048-event witness journal, 8 client
workers and a deterministic 256 KiB artifact over loopback. All nine gates
passed (FD growth <=2; threads <=1; RSS growth <=32 MiB; no incorrect outcomes,
no probe/audit failure, no clipped histogram, budget >=32, active<=1 at drain).

| Resource | Before | After load drained |
|---|---:|---:|
| FD count | 7 | 7 |
| Threads | 2 | 2 |
| RSS KiB | 34956 | 41408 |

Measured 300.107s, ~106.46 mixed requests/s; p50/p95/p99 upper buckets
73/96/125 ms. Final witness budget 1750; no storage failures. Some static
test and packaging work ran during the longer workload, so these timings
are descriptive, not a dedicated comparative performance benchmark. Short
local test passing thresholds does not rule out long-duration leaks.
Not a real physical multi-host test, WAN, production SLO, or independent
security assessment. Container namespaces, if qualified by remote CI,
remain on the same physical runner.

## Release boundary

Actual successful remote image building, runtime restart checks and scan,
long-duration repeated witness refresh, real customer-authorized physical
multi-host and WAN operation, external trust administration, independently
reviewed security and operational acceptance remain mandatory. Do not
interpret a staged context or local wheel as a published production image.
