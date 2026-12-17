# Verified canonical evidence projection — research protocol, 2026-12-17

**Owner:** Greg Thomas Allen — ARF-GTA  
**Status:** isolated research candidate; not product code, not a release, not a merge request.

## Question and predeclared gates

Does moving validation, canonicalization and derivation from every query to
trusted ingestion reduce CPU versus the lean candidate without changing the
original [fidelity contract](FIDELITY_CONTRACT.md)? Does it deliver an economic
advantage once the conventional alternative receives equivalent projections,
indexing, transactional durability and integrity checks? Both questions must be
answered separately. Zero oracle mismatches is mandatory. CPU and actual framed
bytes are measured, not inferred from algorithm complexity. Ingestion and mirror
costs must be reported separately from query costs.

## Representation and trust boundary

In the experimental database only:

- Raw evidence remains canonical observation.v1 bytes in the original raw table,
  with its identity, scope and SHA-256 digest. Raw scope/id index in either arm.
- `projection(id, scope, raw_digest, value, raw_size, alert, tag)`: indexed by
  scope/id. Alert is exactly value >= 900, length is canonical raw byte length;
  identity and scope are validated against the record. Node, seq and detail are
  retained verbatim in raw evidence, not separately duplicated.
- Row tag = HMAC-SHA-256 over a domain separator, length-delimited ASCII id and
  scope, 32-byte raw content digest and fixed-width integer value, length and
  alert. Scope seal = HMAC-SHA-256 over a different domain separator, scope,
  exact count and canonical SHA-256 of the ordered id/digest inventory.
- Per-store random 32-byte HMAC key in a separate local private file (0600),
  fsynced with directory entry. It is not the caller's access token, not stored
  in SQLite, not in this repository. Existing state without key fails closed.
  Wrong key causes verification failure. Local trusted-process research model
  only; no production key management or rotation.
- Ingest validates and canonicalizes each submitted observation; ledger
  computes its digest once and derives the metadata. Existing authenticated
  rows are verified before append/reseal. Raw, projection and seal changes are
  committed atomically in BEGIN IMMEDIATE; unchanged duplicate IDs are
  idempotent; collisions or partial failures roll back. SQLite WAL/FULL sync
  is retained from the source engines.
- Query pins one SQLite read transaction. It joins indexed raw and projection,
  rehashes **every raw byte sequence**, verifies each row's metadata and tag,
  checks projection count and the authenticated ordered scope inventory. No
  unverified summary or requested record may be returned. Within that same
  snapshot, decode only selected raw records (or all in direct mode).
  No repeated validation/canonicalization/JSON parsing of omitted records.
- ARF computes exact count, sum, min, max, threshold alert count and manifest
  from authenticated metadata. Selection includes all alerts and explicit
  requested IDs. It retains the lean candidate's experimental raw-length
  heuristic, single response compression and force-direct option; it is **not**
  the original product's exact two-gzip decision policy.
- The conventional SQL comparator has the same ledger, index and seal, its
  independent source validation and wire implementation, and SQL aggregate and
  SQL record selection. A second, fused conventional comparator uses verified
  metadata directly for reduction and selection: it eliminates SQL rescan
  without adaptive route logic. Neither depends on the ARF production modules.
  Sharing ledger logic deliberately removes unequal integrity costs; it does
  not constitute independent proof of ledger correctness. The original oracle
  is unchanged and computes expected summary/raw records from original fixtures.

## Failure model and deliberate limits

Database-only mutations with intact key and authentic scope inventory are
rejected: modified raw bytes or digest, value/size/alert, tags, scope/identity,
missing/orphan projection, missing raw record, paired record deletion, changed
or absent seal. Missing scope is a hard query failure, not an empty success.
Selected record retrieval uses the verified snapshot, preventing a check/use
gap. Existing integrity failure is not healed by silently resealing on ingest.
Independent gateway still rejects non-exact or stale answers; verification
failure is not a transport fallback. True independent transport bypass remains
the previously tested gateway, outside candidate query modes.

HMAC proves that the trusted ingest path authenticated the stated derivation;
it does not magically prove the metadata was calculated correctly by arbitrary
or compromised code. Independent direct derivation tests and fixture oracle
provide a separate check. Whole valid snapshot rollback (old raw, projection
and seal together), key compromise, trusted-code compromise, or loss of all
scope state/rollback followed by new ingestion are NOT covered; no independent
freshness anchor exists. The gateway with independently known fixtures rejects
stale answers, but deployments need an external trusted freshness guarantee.
This is a bounded integrity experiment, **not** a guarantee that stale data is
impossible. It also still reads/hashes all raw evidence each query; avoiding
those reads would require a new integrity argument rather than an optimization
under this contract.

The ledger is fresh-store only; there is no migration or backfill. No
distributed coordination, new production interfaces, power, dollar or model
inference claims.

## Reproduce

From this branch, no live traffic or external dependencies are needed beyond
Python and Node for existing interop tests:

```sh
python3 -m unittest discover -s tests -v
python3 -m evaluation.benchmark --nodes 4096 --repeats 3 --seed 2026 --include-projection --output projection-2026.json
python3 -m evaluation.benchmark --nodes 4096 --repeats 3 --seed 2027 --include-projection --output projection-2027.json
```

Same five fixtures, two seeds, 64 scopes per workload, three measured queries
per scope per arm. New arms run in separate processes/stores/keys; warmups and
oracle CPU excluded from comparison. Original source full, tuned SQL and ARF
and lean retained. See [measured report](../validation/2026-12-17/projection/README.md)
for results, full per-request evidence, exact environment and caveats.

Offline replay also accepts `--include-projection` and explicit
`--confirm-consented-and-sanitized`. It never writes decisions into a real
stream; only aggregate output. Do not claim real-workload validation until
Greg provides the consented sanitized dataset. No real fixture is committed.
