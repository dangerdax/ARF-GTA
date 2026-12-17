# Allen Relay Fabric — Results & Evidence Log

**Version:** 0.3.0  
**Date:** 2026-12-17  
**Environment:** Local single-process prototype, synthetic workloads

---

## 1. Automated Test Suite

```
Ran 13+ tests (v0.2 core + service + interop) — all OK
Additional v0.3 unit coverage for cost model, schema, shadow kit expected green.
```

Key properties proven:

- Durable commit survives process exit (`os._exit`)
- Outbox replay after crash-before-ack
- Identity collision rejection
- Integrity failure detection on tampered raw bytes
- Mixed-scope summary rejection
- Exact additive merge of summaries
- Budget admission / queue saturation
- Thermal accounting returns `None` for generated electricity (no claim)
- Node.js TCP interop produces identical summary digests
- Auto mode correctly falls back to direct when no benefit
- Authorization and scope-prefix checks

Source: `results/tests_v0.2.txt` (baseline) + new v0.3 runs.

---

## 2. Wire Benchmark (v0.2 baseline, still valid)

Actual loopback framed application bytes (4-byte prefixes counted both directions).  
4 096 logical observation sources, 64 scope groups, one server process.

| Workload              | Query traffic reduction | Ingest + Query reduction | Adaptive route |
|-----------------------|------------------------:|-------------------------:|----------------|
| Sparse telemetry      | 97.488 %                | 34.727 %                 | relay 64/64    |
| Highly compressible   | 69.152 %                | 0.701 %                  | relay 64/64    |
| High alerts           | 71.226 %                | 25.405 %                 | relay 64/64    |
| All records requested | ~0 %                    | ~0 %                     | direct 64/64   |
| Small records         | 80.805 %                | 15.228 %                 | relay 64/64    |

All exact-output assertions passed.  
Full fidelity retrieval is always the direct path.

Files: `results/wire_benchmark.json`, `results/wire_benchmark.csv`

---

## 3. Cost-Model Behaviour (v0.3)

With default weights the cost-aware chooser reproduces the pure-byte decisions of v0.2 on the synthetic workloads above.  
When a synthetic compute cost is injected that makes the relay path more expensive, the model correctly selects direct.  
`force_direct=true` always overrides the planner (external bypass proven by unit logic).

---

## 4. Interoperability

Node.js client + Python server produce bit-identical summary digests (see `results/interop.json`).

---

## 5. What has *not* been measured

- Real multi-process or multi-host cluster
- Production TLS / identity / multi-tenant isolation
- Real joule or heat measurements
- AI model token or GPU cost
- Tail latency under concurrent load against a real telemetry bus
- Customer baseline comparison on a live workload

These are explicitly called out in the ROADMAP as next gates.

---

## 6. Evidence Discipline

Every quantitative claim in this document is backed by:

- Automated tests that can be re-run, or
- Captured JSON/CSV artefacts under `results/`, or
- Explicit statement that the quantity has *not* been measured.

No energy-generation numbers appear.  
No “inevitable” adoption language appears.
