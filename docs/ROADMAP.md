# Allen Relay Fabric — Development Roadmap

**Current:** v0.3.0 (local reference + cost model + observability + shadow kit)  
**Horizon:** production-ready single-site pilot → multi-site mesh

---

## Completed in v0.3

- [x] Multi-factor cost model (`cost.py`)
- [x] Cost-aware route selection with `force_direct` external bypass
- [x] In-process metrics + `metrics` operation
- [x] Explicit schema registry and version tags
- [x] Shadow-mode evaluation kit
- [x] Store size telemetry
- [x] Full SPEC, RESULTS, ROADMAP documentation
- [x] Backward-compatible with v0.2 contracts

---

## Near-term (v0.4 — Evaluation Kit)

Priority order:

1. **Shadow sidecar packaging**  
   Container / single-binary that can attach to a real telemetry stream, run ARF in parallel, and emit side-by-side reports (correctness, bytes, latency) without touching the live path.

2. **Real workload replay harness**  
   Accept sanitized OpenTelemetry / Kafka / NATS traces; compare against strong incumbent baselines (pre-aggregation, compression, existing caches).

3. **Latency & CPU cost measurement**  
   Instrument the planner with actual wall-clock and CPU time so the cost model is no longer a pure byte proxy.

4. **Schema migration scaffolding**  
   Define the first observation.v2 candidate and a pure-function migration path that preserves digests for unchanged fields.

5. **Expanded language workers**  
   Formal capability interface + at least one Go or Rust deterministic worker example.

---

## Mid-term (v0.5 — Single-site Pilot)

Gate criteria (must all be true before calling it a pilot):

- Zero mismatches against an agreed deterministic contract on the evaluation suite
- No lost required records through crash / restart tests
- Documented privacy & security boundary
- Acceptable p95 / p99 latency under load
- Meaningful *net* cost improvement vs customer-tuned baseline

Engineering work:

- Authenticated transport (TLS + rotating tokens or mTLS)
- Explicit deny-by-default + tenant isolation
- Quotas, timeouts, audit export
- Schema lifecycle + retention / compaction policy
- Non-root packaging (container / VM / binary)
- External direct-path rollback switch (independent of planner)
- Independent health checks

---

## Later (v0.6+ — Distributed & AI)

- Partition ownership + replicated commit with explicit durability contract
- Snapshot epochs, backpressure, chaos tests
- Scale report from 16 → 64 → 256 → 1 024+ real processes (no fabricated node counts)
- Deterministic + cached path before any model call
- Quality floor + independent evaluation for AI-assisted tasks
- Optional DPU / SmartNIC offload only after software proof of bottleneck
- Heat-recovery branch remains a completely separate thermodynamic validation track

---

## Explicitly deferred / out of scope forever for this product line

- Claims of net energy generation from information reduction
- Replacement of CPUs, networks, databases or entire data centres
- Physical resonator / optical / Q5 hardware as a dependency of the software product
- Any “inevitable” market language; adoption remains evidence-gated

---

## Recommended next concrete action

1. Run the full v0.3 test + wire-benchmark suite and archive the results (already prepared).
2. Choose one real (even small) telemetry or log workload and wire the shadow kit against it.
3. Decide whether the next engineering push is **evaluation harness** or **security packaging** for a controlled pilot conversation.
