# ARF engineering roadmap

Proposed milestones, not released versions. Keep v0.2.0 source intact until changes have reproducible tests.

| Version | Focus | Evidence required before promotion |
| --- | --- | --- |
| v0.2.0 | Original local baseline | Source archive SHA-256; passing exactness and interoperability tests |
| v0.2.1 | Total-task cost instrumentation, external direct-path bypass, outbox crash hardening | Repeatable CPU/wall-time/memory/bytes measurements, no exactness regression, realistic direct-path baseline, crash-injection results |
| v0.3 | Deterministic capability interface and shadow-mode evaluation kit; exploratory AI-worker routing | Same-fidelity comparisons against tuned baselines; measured token/cost results before any AI savings claim |
| v0.4 | Schema lifecycle, multi-cell hierarchy and explicit failure semantics | Multi-process/site tests for replay, consistency, failures and resource bounds |
| v0.5 | Pilot-grade hardening and observability | Auth/TLS isolation review, auditable decisions, approved consented workloads, external security review and independent pilot data |
| v1.0 | Commercial release candidate | Repeatable paid-customer value and operational/support readiness |

## Design invariants

Unknown stays unknown; no silent loss of required evidence; exact deterministic transforms; authorized scopes; result provenance; reversible direct execution; fail closed on integrity/access faults. Preserve the original raw result files separately from fresh measurements. Keep simulated, measured, proposed and field-validated claims visibly distinct.

## Next prioritized work

1. Instrument total task cost, including CPU, memory, latency and transfer/retry cost; explicitly document units and constraints.
2. Design client/gateway-controlled external bypass and shadow-mode evaluation.
3. Bound retained outbox state; add crash-injection/epoch tests.
4. Specify versioned capability, schema and worker contracts.
5. Add reproducible CI with Python and Node, metrics, and security review before deployment.
