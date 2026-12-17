# v0.3.0 reproduction — 2026-12-17

Source: unchanged Allen_Relay_Fabric_v0.3.0_FULL.zip, SHA-256 ecc8793a37d31e8bbacf3920d849ed97502a2b9e5180e60920d638ca577ad365.

Local Python 3.12.16 and Node.js 24.24.0.

- `python3 -m unittest discover -s tests -v`: 22 tests passed, zero failures.
- `python3 -m relayfabric.wire_benchmark --nodes 512 4096 --output /tmp/arf-v03-recheck.json`: success; all exact aggregate and required-record assertions passed.

## Fresh measured results at 4096 logical sources, 64 scope groups

| Workload | Query-byte reduction | Ingest + query reduction | Route |
| --- | ---: | ---: | --- |
| Telemetry | 97.472% | 34.722% | Relay 64/64 |
| Compressible | 68.689% | 0.703% | Relay 64/64 |
| High alerts | 71.211% | 25.400% | Relay 64/64 |
| Full retrieval | 0.003% | 0.001% | Direct 64/64 |
| Small records | 80.420% | 15.192% | Relay 64/64 |

Single-process synthetic loopback workload. No customer baseline comparison, model cost or power measurement. Original release logs in results/ remain unchanged; the original historical benchmark belongs to v0.2.0.

## Import review: scope and next tests

- The cost model supports multiple terms, but the live service currently passes framed compressed response byte sizes only. Default compute values are zero; no measured CPU, memory, token or real monetary costs enter the route decision.
- The client can request `force_direct`, but the query still traverses the ARF service and SQLite store. An independent externally controlled bypass remains unimplemented and independently unverified.
- Shadow evaluator currently compares a shared summary object and uses uncompressed encoded lengths; its equality test alone is not an independent baseline correctness proof or actual wire-byte measurement.
- Additional gates: independent direct-path output oracle, explicit force_direct integration test and strict boolean validation, measured end-to-end CPU/latency/bytes, production identity/TLS review, controlled real-workload evaluation. No release code changes were made during import.
