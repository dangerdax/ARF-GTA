# Verified cache freshness and concurrent delivery — research protocol

**Greg Thomas Allen / ARF-GTA — research only, not a release.**

## Question

Does amortizing verified overlapping work still save CPU and actual framed
bytes when consumers arrive independently and must each receive an exact
response, and when the authoritative source changes? Does ARF outperform a
conventional coalescing, shared materialization and cache approach with the
same integrity and freshness rules? Compare fairly, report negative results.

## Model and trust boundary

- Independent process/store/token for each source arm. A local broker accepts
  individual authorized TCP connections, independently checks each credential
  and scope, collects demands for at most the configured 2 ms arrival window
  (or 32 demands, whichever first), groups only same-scope demands with
  distinct credentials, forwards to the source, and reconstructs and sends an
  original individual response on each consumer connection. Queue max 128;
  source failure, rejected demand or invalid cache/response results in failure,
  not a cached success. Serialized coordinator; bounded queue is not a
  production overload, deadline or fairness guarantee. Wait behind prior
  cohorts and OS/thread scheduling may extend end-to-end latency.
- Research delta representation: broker hints list cached [id, raw SHA-256]
  pairs for the requested scope; untrusted hints are not evidence. Source
  pins the existing SQLite read transaction, verifies **every raw record**
  on each cohort (authenticated projection/seal for both projected arms), and
  calculates the exact current summary, provenance and per-demand selection.
  Returns current refs [id,digest] for the union, new/missing raw records,
  and per-consumer selections. A hit merely avoids retransmitting and
  re-materializing a matching record; no cached summary acts as freshness.
- Broker cache contains immutable canonical bytes keyed by scope and ID with
  digest, bounded to eight scopes and eight MiB total, with eviction. Decoder
  hashes every referenced record (old or newly delivered), checks ID/scope
  and digest plus union coverage/order, rejects missing/extra or invalid
  references. Only after complete structural/digest checks may it update
  cache and send the reconstructed original result. Consumers see their own
  individual authorized selection; the trusted broker sees the union. The
  unchanged independent fixture oracle verifies all individual outputs.
- Appends/replays obey the unchanged observation contract and original durable
  store semantics. A cache hit requires a new source read; source loss and
  corruption fail closed. After committed append, new transactions see the new
  scope manifest; unchanged records with matching raw digest may be reused.
  No stale-while-revalidate mode or TTL substitution. Scope deletion or mutable
  existing-ID semantics are not introduced. Source raw hash and prior
  projection authentication limits remain, including external-key trust and
  whole valid database snapshot rollback not detectable in isolation.
- Benchmark source updates commit at explicit barriers between concurrent
  waves. An additional test races a read with a commit and requires one
  complete valid snapshot plus a definitely fresh post-ack read. No actual
  concurrent writer throughput benchmark, real arrival trace, WAN, production
  tenancy, security or cross-process consumer computation. All credentials
  randomized locally, omitted from result logs. The previously validated
  independent direct gateway is unchanged, not implicitly used as a fallback.

## Fair comparison and measurement

Five arms, each with its own source process and broker:
1. ARF projected union (coalescing, no cache)
2. ARF projected delta (coalescing + verified record cache)
3. Conventional authenticated projected union (coalescing, no cache)
4. Conventional authenticated projected delta (same coalescing + cache,
   identical digest validation, scope seal, decoder and bounded cache)
5. Conventional raw delta (equally coalesced/cached; raw SHA-256 checks only,
   not equal protection against an adversarial DB rewrite)

The conventional projected delta uses exactly the shared source and broker
mechanism and same integrity model; difference is ARF adaptive route choice.
Conventional raw delta is a useful additional lower-integrity comparator.
Prior synthetic serial and expanded union results are retained unmodified.

Five original synthetic workloads, 128 logical sources (2 x64 scopes per
workload), two seeds, simultaneous arrival cohorts of 1, 8 and 16 concurrent
consumer threads. Each size has independent scopes; each starts with 56
observations cold, warm repeated demand, commits remaining 8, then updated
and updated-warm waves. Exact same demand sequence across arms; shuffled arm
and scenario order. Actual batch size arises from arrivals and scheduling,
not predetermined by the cohort size. Cache hits counted per *source reference*
(not per consumer); even the first cold wave may contain subsequent cache
hits if broker splits it into multiple source calls.

Measure application framed bytes separately per TCP leg (consumer-to-broker
and broker-to-source, request + response). Query CPU charges whole
broker+consumer process once per wave (all threads, including scheduling,
compression and decode); add independent source handler process CPU. Do not
sum per-thread process CPU counters; oracle CPU charged separately. Individual
consumer elapsed latency includes queue/batch/source/delivery time from each
client call; wave wall includes thread scheduling. Ingest measured separately;
CPU excludes process startup/accept-loop for source, kernel/power etc. This is
a serial sequence of concurrent controlled waves, not open-loop sustained
load. No downstream network compression across independently delivered
consumer responses; standard original response framing/gzip is used for each.

## Reproduce

```sh
python3 -m unittest discover -s tests -v
python3 -m evaluation.fresh_benchmark --nodes 128 --levels 1 8 16 --window-ms 2 --seed 2026 --output fresh-2026.json
python3 -m evaluation.fresh_benchmark --nodes 128 --levels 1 8 16 --window-ms 2 --seed 2027 --output fresh-2027.json
```

Acceptance: no oracle mismatch; record freshness/integrity fault rejection;
report end-to-end CPU, both wire legs and latency including ingestion. Do not
claim unique architecture advantage unless it reliably beats the equal
projected conventional path. This is not a release; product and original
contract remain unchanged. Real consented workload remains pending.
