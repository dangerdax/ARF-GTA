# ARF core-claim evaluation contract — proof protocol 1

**Scope:** test-only contract for the unchanged v0.3.0 prototype, not a released product protocol or independent third-party certification.

## Claim and decision gates

For a fixed complete authorized observation snapshot and query, an ARF task must produce the same exact semantic result as a separately implemented oracle, with all required evidence available and no cross-scope leakage. Only then compare cost against a tuned independent baseline. A favorable full-record comparison alone is insufficient.

1. **Fidelity (hard gate):** zero mismatch on aggregate fields, manifest SHA-256 and required complete record content; reject missing/extra/duplicate records and unauthorized, stale, malformed or corrupted results. No tolerance or approximation. A failure means no economic success can be claimed.
2. **Cost (hard gate for demonstrated advantage):** compare actually received/sent framed application bytes, separately observed client+server handler CPU, end-to-end wall latency, and ingestion/mirroring overhead for equivalent tasks. A lower total cost requires justified weights or direct dominance, not bytes alone.
3. **Reversibility (hard gate):** an explicitly selected direct route works without an ARF process, token or DB. An optional automatic fallback is permitted only for transport loss with a separately authorized, complete, verified source snapshot. Auth denial, invalid protocol, mismatched provenance or corrupted evidence fails closed.
4. **Shadow evaluation:** only with permission and a sanitized workload; isolated offline replay first, no writes to a real source or live decision path. Real deployment and costs remain unproven.

## Data and query

- observation.v1 exactly: id/scope/node/seq/value/detail/type, bounds from the published specification. Strings nonempty printable ASCII; scope max 128, detail max 65,536; node/seq integer 0..2^53-1; value integer -1,000,000..1,000,000. No bool-as-int.
- One complete immutable nonempty authorized scope snapshot, maximum 512 unique observations; globally unique IDs in the replay input; requested IDs unique and present. No duplicate/missing inputs or mixed scopes.
- Threshold is 900 inclusive. Requested evidence = requested IDs union alerts. Two representation modes: (A) full scope raw records with exact summary; (B) exactly required raw records with the same summary. A full response is allowed on a partial query only because all fixture scope records are authorized; it is not minimal disclosure. Full retrieval requires the full representation.
- Return records sorted lexicographically by ID. Exact canonical JSON content including all fields; no records from another scope or snapshot. Empty selected evidence allowed when no requests/alerts.
- Summary fields: type/schema both summary.v1, scope, count, sum, min, max, alerts, threshold, manifest_sha256. All equality exact with types. Sum bounded by JS-safe integer. Manifest = SHA-256 of canonical JSON list of [ID, SHA-256(canonical observation)] sorted by ID.
- Envelopes: ok must be true Boolean, version arf/1, schema summary.v1, route direct/relay. Result metadata cannot substitute for independently checked content.

## Independence / measurement limits

- `evaluation/oracle.py`: stdlib-only fixture-derived oracle; no ARF or reference-server imports. Separate, frozen expected record bytes and summary; mutations and a cross-implementation static manifest vector tested.
- `evaluation/direct_source.py`: independent SQL aggregate and indexed selective retrieval, own SQLite FULL/WAL DB, separate process/port/token, same JSON/framing/gzip6. Hash-checks all evidence every query. Full variant returns all evidence; tuned variant reduces/selects at source, compressing only the chosen result.
- `evaluation/worker.py`: instrumented evaluation wrapper around the original ARF Handler/DataPlane, no core changes. Times handler process CPU, not whole-host CPU, startup, accept-loop or power. Client CPU covers serialization to decoded response. Oracle CPU is separately recorded and not charged to measured paths; source and mirror ingestion are separately counted. Actual TCP application frames, not TCP/IP headers/retransmissions; successful frames only. Requests are serial loopback; no concurrency or production generalization.
- `evaluation/harness.py`: test-only gateway with a trusted complete expected fixture, not a production verifier that can operate without full evidence. Source remains separately available while ARF is stopped/removed. It does not silently fall back on rejected or incorrect responses.
- Baseline is intentionally strong and locally tuned, not an independently audited production system; hashing protects against raw corruption under this model, not an attacker who rewrites raw bytes **and** trusted digests.

## Commands

```sh
python3 -m unittest discover -s tests -v
python3 -m evaluation.benchmark --nodes 4096 --repeats 3 --output my_proof.json
```

The new evidence and negative results are in [core-proof](../validation/2026-12-17/core-proof/README.md). Measured historical release artifacts are not overwritten.
