# Allen Relay Fabric — Technical Specification v0.3.0

**Status:** Local reference prototype + architecture specification  
**Date:** 2026-12-17  
**Lineage:** Independent research from Greg Allen recursive information architecture / GTA-Effect / Allen Resonator concepts.  
**Explicitly not:** QuasarOS, production appliance, energy-generation system, distributed cluster.

---

## 1. Purpose

Reduce the total cost of completing a *correct* task across an existing distributed computing environment by:

1. Keeping raw evidence local and content-addressed.
2. Performing exact deterministic reductions (count / sum / min / max / threshold / manifest).
3. Choosing the cheaper verified response path (direct vs relay) under explicit policy.
4. Returning exact provenance and allowing an external direct-path bypass at any time.

Primary metric: **cost per correctly completed task**, not raw byte reduction alone.

---

## 2. Core Contracts

### 2.1 Observation (observation.v1)

```json
{
  "id": "<ascii string>",
  "scope": "<ascii string>",
  "node": <non-neg int ≤ 2^53-1>,
  "seq": <non-neg int ≤ 2^53-1>,
  "value": <int |value| ≤ 1_000_000>,
  "detail": "<ascii printable ≤ 65536 chars>",
  "type": "observation.v1"
}
```

- Canonical encoding: `json.dumps(..., sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)`
- Digest: SHA-256 of the encoded bytes (hex).
- Identity collision with different content is rejected.
- Integrity is re-checked on every read.

### 2.2 Summary (summary.v1)

```json
{
  "type": "summary.v1",
  "scope": "<string>",
  "count": <int>,
  "sum": <int>,
  "min": <int>,
  "max": <int>,
  "alerts": <int>,
  "manifest_sha256": "<hex>",
  "threshold": <int>,
  "schema": "summary.v1"
}
```

Recursive merge is additive only (no mean-of-means). Branch factor default = 8.

### 2.3 Wire Protocol (arf/1)

- Transport: TCP, loopback only in the reference implementation.
- Framing: 4-byte big-endian length + payload.
- Request: UTF-8 JSON.
- Response: gzip (level 6, mtime=0) of UTF-8 JSON.
- Max frame: 16 MiB.
- Max records per scope / batch: 512.
- Authentication: shared token compared with `hmac.compare_digest`. Scope must start with configured prefix.
- Operations:
  - `ingest` — durable batch of observations
  - `query` — exact retrieval + adaptive / forced routing
  - `metrics` — in-process counters + store stats (v0.3)

### 2.4 Query modes

| mode | behaviour |
|------|-----------|
| `direct` | Always return full records + summary |
| `relay` | Always return summary + selected (requested IDs ∪ alerts) |
| `auto` | Cost-aware selection (default 5 % relative improvement required) |
| + `force_direct=true` | External client/gateway override; ignores planner |

---

## 3. Durability & Integrity

- SQLite with WAL + `synchronous=FULL`.
- Transactions for ingest + outbox enqueue.
- Outbox/ack pattern for crash-before-ack recovery.
- Content-addressed digests on every read.
- Restart + process-exit tests included.

---

## 4. Cost Model (v0.3)

```
J(p) = w_net·bytes + w_cpu·ms + w_store·bytes + w_retry·penalty
     + w_model·tokens + w_platform·amortized
```

Default weights favour network bytes (the dominant measured quantity in the current prototype).  
Full-fidelity requests and `force_direct` always take the direct path.  
No energy-generation term exists.

---

## 5. Observability

In-process metrics (thread-safe):

- Counters: `requests_total`, `auth_failures`, `ingest_events`, `route_direct`, `route_relay`, `errors`
- Histograms: `request_latency_ms`, `ingest_batch_size`
- Store: event count, pending outbox count

Exposed via the `metrics` operation (still requires valid token).

---

## 6. Explicit Non-Goals (v0.3)

- Distributed consensus or multi-process cell hierarchy
- TLS / mTLS / production identity
- AI model execution or token accounting (hooks only)
- Real joule metering or heat-to-work conversion claims
- Transparent network interception (sidecar / gateway only)
- Replacement of existing message buses, databases or schedulers

---

## 7. Compatibility

v0.3 wire and observation contracts are backward-compatible with v0.2 clients.  
New fields (`schema`, `force_direct`, `metrics` op) are additive.

---

## 8. Security Posture (prototype)

- Loopback only.
- Shared environment token + scope-prefix check.
- No encryption, no rotation, no tenant isolation, no audit export.
- Suitable only for local research and controlled evaluation.
