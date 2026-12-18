# a21 streaming witness qualification

## Security invariant

The witnessed hot path validates the exact version-1 canonical event bytes,
record bounds, sequence, generation ordering, first link, every chain link,
every SHA-256 digest, retained count, head, exact approved policy and external
checkpoint. It executes within the same SQLite transaction as the protected
operation. No previously successful verdict is cached across admissions.
Only the first event, witness-anchor event and last linkage need be retained
in application memory. Export and independent witness review still use the
full JSON parser and snapshot verifier.

The original threat boundary is unchanged: an independently administered
latest witness approval is required; the unanchored tail can be rewritten
into a self-consistent valid chain by an attacker with database write access.
The scanner cannot establish physical storage integrity, availability, or
authenticity of that tail. It remains linear in retained event count.

## Matched lab

Compare a20 head `8e0ffb277a298e9083008a891376118ef5ab859c` with a21
streaming scanner. Both used Python 3.12.16 / SQLite 3.55.0 on the same
local Linux host. Run sequentially using the same
`benchmark_streaming_witness.py` from each source tree; see its docstring.
This records five warmed same-policy calls per capacity and a four-worker
loopback workload (48 timed alternating valid and invalid requests, 256 KiB
legitimate artifact, separate TLS sessions). No WAN, multi-host workload,
cross-platform or production-scale claim. These are single matched runs
after a preliminary repeat; they are not uncertainty intervals or SLOs.

| Retained events | a20 median ms | a21 median ms | Reduction |
|---:|---:|---:|---:|
| 16 | 0.387 | 0.054 | 86.1% |
| 128 | 2.618 | 0.555 | 78.8% |
| 2,048 | 38.593 | 5.806 | 85.0% |
| 8,192 | 152.748 | 23.749 | 84.5% |
| 65,536 | 1247.144 | 188.812 | 84.9% |

| Retained events | a20 requests/s | a21 requests/s | Speedup |
|---:|---:|---:|---:|
| 2,048 | 15.87 | 84.56 | 5.33x |
| 8,192 | 4.66 | 30.25 | 6.49x |

Every timed legitimate transfer matched exact source bytes and every timed
unauthorized request returned 401 with empty body: 48 of each per version
across both capacities. Warm-up and final exact controls also passed.
Raw per-call timing and verdict data: `a20-matched.json`, `a21-matched.json`.

## Regression scope

The new test file differentially compares SQLite admission against the
independent JSON/export verifier: 2,000 seeded, rehashed tail mutations,
valid event grammar and numeric boundaries, malformed and extra fields,
a rehashed fork at the signed anchor, the pruned-predecessor boundary,
and proof that every retained row is hashed on every admission. Valid
unanchored-tail mutations that the previous trust model accepts are not
reported as rejected. The test also prohibits use outside a transaction.

Future work: independently reviewed incremental or segmented trust design,
durable audit counts, real WAN workloads, hash-locked dependencies and
signed provenance. No commercial throughput or certification guarantee.
