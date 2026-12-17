# Allen Relay Fabric — v0.2.0
Independent local research prototype from Greg Allen's recursive information architecture, GTA-Effect and Allen Resonator concepts. Not QuasarOS. No public release or license grant.

**Start here:** [Product design](docs/PRODUCT_DESIGN.md). Previous design retained in [BLUEPRINT.md](docs/BLUEPRINT.md) as historical v0.1 baseline.

## Run
Python 3.11+, optional Node.js 20+ for actual JavaScript interoperability.
From the extracted project folder:
```sh
python3 -m unittest discover -s tests -v
python3 -m relayfabric.wire_benchmark --nodes 512 4096 --output results/recheck.json
```

Standalone local service (in a private terminal; use a random secret):
```sh
export ARF_TOKEN="$(python3 -c 'import secrets;print(secrets.token_hex(24))')"
python3 -m relayfabric.service --db local.db --port 7878
```
The service listens only on 127.0.0.1, using 4-byte big-endian size + UTF-8 JSON request and size + gzip JSON response. In another process, supply the same token privately and use `relayfabric.service.call` or `node adapters/tcp_client.mjs 7878 cell-example` after ingesting the scope. Do not expose this protocol to an untrusted network. See code for the exact v1 observation fields and operation contracts.

## Included
- `service.py`: local TCP service and Python client, durable batch ingest, exact query, direct and adaptive routing
- `core.py`: scoped evidence, canonical data validation, recursive aggregation, outbox replay, admission budget, thermal accounting
- `router.py`: deterministic capability routing experiment
- `adapters/tcp_client.mjs`: native Node client
- `wire_benchmark.py`: actual local application-wire byte accounting
- `tests/`: 13 tests, including process restart and Node interoperability
- `results/`: v0.2 test log and wire benchmark; older v0.1 results and offline benchmark retained for reference
- `docs/PRODUCT_DESIGN.md`: future architecture, adoption roadmap, evidence and limits

**Boundaries:** local prototype with synthetic logical sources, not distributed cluster or production-grade security. Adaptive routing currently compares compressed response size, not total cost or compute. No AI inference or power measurements. All energy-generation claims are outside this product.
