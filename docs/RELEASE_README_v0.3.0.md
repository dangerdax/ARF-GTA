# Allen Relay Fabric — v0.3.0

Independent local research prototype from Greg Allen's recursive information architecture, GTA-Effect and Allen Resonator concepts.  
**Not QuasarOS.** No public release or license grant.

**Start here:** [docs/SPEC.md](docs/SPEC.md) → [docs/PRODUCT_DESIGN.md](docs/PRODUCT_DESIGN.md) → [docs/ROADMAP.md](docs/ROADMAP.md)

## What changed in v0.3

| Area | Change |
|------|--------|
| Cost model | Multi-factor `J(p)` estimator + cost-aware route selection |
| Observability | In-process metrics (counters + latency histograms) + `/metrics` op |
| Schema | Explicit schema registry + version tags on summaries |
| External bypass | `force_direct=true` on query (true client/gateway override) |
| Shadow kit | Offline side-by-side evaluator (`relayfabric/shadow.py`) |
| Store telemetry | `store_stats()` for event/outbox counts |
| Docs | Full SPEC, updated PRODUCT_DESIGN, RESULTS, ROADMAP |

Core contracts (observation.v1, summary.v1, TCP framing, SQLite durability) remain compatible with v0.2.

## Run

Python 3.11+, optional Node.js 20+ for JavaScript interoperability.

```sh
# From the extracted project folder
python3 -m unittest discover -s tests -v
python3 -m relayfabric.wire_benchmark --nodes 512 4096 --output results/recheck.json

# Standalone local service (private terminal; random secret)
export ARF_TOKEN="$(python3 -c 'import secrets;print(secrets.token_hex(24))')"
python3 -m relayfabric.service --db local.db --port 7878
```

Service listens **only on 127.0.0.1**. Protocol: 4-byte big-endian size + UTF-8 JSON request → size + gzip JSON response.  
Do **not** expose this protocol to an untrusted network.

## Included

- `service.py` — local TCP service + Python client, durable batch ingest, exact query, cost-aware + force_direct routing, metrics op
- `core.py` — scoped evidence, canonical validation, recursive aggregation, outbox replay, admission budget, thermal accounting (illustrative)
- `cost.py` — multi-factor cost model
- `metrics.py` — counters + histograms
- `schema.py` — schema registry
- `shadow.py` — shadow-mode evaluation kit
- `router.py` — deterministic capability routing
- `adapters/` — Node TCP client + summary worker
- `tests/` — extended test suite
- `docs/` — SPEC, PRODUCT_DESIGN, ROADMAP, RESULTS
- `results/` — captured test + wire benchmark outputs

**Boundaries:** local prototype with synthetic logical sources. Not a distributed cluster. Adaptive routing uses cost model (bytes + compute proxy). No AI inference or real power measurements. All energy-generation claims are outside this product.
