# Allen Relay Fabric — adaptive intelligence data plane
**Product design v0.2 • Greg Allen's standalone product initiative • December 2026**

Status: architecture proposal plus a runnable local reference prototype. Not a production product, patent claim, performance guarantee, or affiliation with QuasarOS. No universal reduction is claimed. The working name has not been checked for trademark clearance.

## 1. The product decision

ARF's purpose is to reduce the total cost of completing a correct task across an existing distributed computing environment: not simply compress every byte. It is a software-first, bootstrappable coprocessor for **information movement and computation placement**, installed beside applications and infrastructure already in use. It makes local compute, evidence retrieval, deterministic transforms, caches, conventional network delivery and AI available through one governed capability interface.

The initial customer wedge is high-volume observability, event/telemetry aggregation, and AI-assisted incident triage. A team can run an evaluator against a consented workload, compare ARF with its own tuned baseline, and deploy it in shadow mode. Later move into AI context routing, inference orchestration, cross-language execution, edge cells, and optionally hardware offload. Do not attempt to replace CPUs, networks, databases, schedulers or entire data centres.

Adoption premise: reversible installation + demonstrated savings + security + no correctness regression. "Inevitable" is an ambition, not a prediction.

## 2. Architecture

```text
 Application and agent workload / existing message bus / telemetry
                              |
                    typed task envelope
                              |
       +---------- policy + admission + identity ----------+
       |                      |                             |
       |                adaptive planner                   |
       |         estimate cost and validate goals          |
       |                      |                             |
       |         +------------+-------------+               |
       |         |                          |               |
       |  Direct existing path        ARF local cell        |
       |  (safe and reversible)       evidence vault        |
       |                              exact transforms      |
       |                              cache / capabilities  |
       |                              alert / retrieval     |
       |                              optional AI worker    |
       |                                   |                |
       +---------- verified result / provenance ------------+
                              |
            rack relay <-> site relay <-> regional mesh
                              |
              measurement / replay / health / budgets
                              |
                    policy feedback to planner
```

A proposed task can specify schema/version, tenant and purpose, stable idempotency key, deadline, byte/compute budgets, fidelity class, permitted capabilities, and provenance requirement. The local cell stores content before reducing it. The facilitator chooses where/how to do work; a courier moves only authorized data/references; a deterministic verifier checks invariants. AI can propose or extract but cannot silently alter authoritative evidence, authorize access or approve actions. Unknown is not zero; an incomplete result is labeled as incomplete.

The hierarchy is logical and sharded, not a single global controller. Each cell owns its evidence. Rack/site relays aggregate disjoint partitions, carry watermarks and coverage, and route requests downward. Lateral peers cooperate when policy permits. For production, define snapshot epochs, bounded queues, ownership and overlap proof, repeatable query semantics, retention and backpressure; out-of-order corrections are versioned, not silently merged. The current prototype runs one cell service in one process, not this distributed topology.

## 3. Best-of-all-worlds mechanisms

| mechanism | intended advantage | guardrail / state |
|---|---|---|
| Content-addressed evidence | Reference unchanged data, pull exact records | Scoped IDs, digest verification; implemented locally, not distributed |
| Exact reduction | Aggregate locally before crossing a boundary | Only supported count/sum/min/max/threshold/manifest; implemented locally |
| Delta / cache | Reuse known state; send changes | Versioned cache keys and applicability, invalidation, stale indicators; proposed |
| Capability routing | Python, Rust, Go, C++, JavaScript, Java, etc. cooperate | Schema and declared effects; Python and Node tested, others proposed |
| Model selection / context retrieval | Avoid repeated expensive inference and large prompts | Prefer deterministic work where valid; scoped cache, model/version/evaluation; proposed |
| Budget / damping | Reduce retries, runaway agent calls and queue amplification | Admission and bounded rate/queue demonstrated separately; integrate later |
| Adaptive route | Direct passthrough whenever relay is not beneficial | Actual gzip response-byte comparison implemented; cost and latency gates proposed |
| Durable events / replay | Recover after failures without inventing results | Local SQLite tests; replicas/partitions/outbox transport proposed |
| Energy telemetry | Track joules and useful throughput, not just bytes | Read-only measurements and explicit boundaries; not implemented |
| Hardware accelerator | Improve CPU overhead where profiling justifies it | Software ABI first, optional DPU/SmartNIC path later; not implemented |
| Heat-recovery branch | Assess actual useful waste heat | Independent thermodynamic and hardware validation; not a data-to-electricity claim |

## 4. Adaptive policy and optimization target

The correct unit is **cost per correctly completed task**. For a path p, estimate
`J(p) = network_cost + compute_cost + model_cost + storage_cost + retry_cost + amortized_platform_cost`.
A deployment may also constrain energy, latency, service-level objectives and budget. Do not add unlike units without converting them to a defined objective or constraints. Choose lowest measured J only among feasible routes (authorized, verified, availability and deadline constraints satisfied). Use confidence ranges and an overhead margin; otherwise take the conventional direct path. Always require exact evidence for audit/critical requests. A failed integrity check is an error, not permission to bypass security.

Version 0.2 only chooses on actual compressed response bytes, with 5% minimum improvement in auto mode. It constructs the two responses for comparison, which itself costs CPU. No latency/cost governor, learning, production gateway or transparent bypass currently exists. Direct mode in this prototype sends all source records plus the same exact summary; auto returns the same summary and all alerts / requested records, or direct. A request for all records selects direct. A truly external bypass will exist outside the planner, selectable at the gateway or client, not merely another internal handler.

## 5. Engineering links to prior research

From the prior Allen Resonator and GTA-Effect research, carry forward the organizing intuitions rather than unvalidated physics claims:
- Recursion/self-similarity -> bounded hierarchy and repeatable aggregation contracts across cells, racks and regions. Möbius analogy -> versioned feedback from outcomes to future route choices, not a required non-orientable physical topology.
- Resonance -> identify reusable repeated patterns; deterministic deduplication, caching, grouping; no physical resonance needed.
- Polarity -> signed control signals, priorities, positive/negative feedback. Damping -> admission, retry limits and congestion backoff, not a physical force law.
- Extraction -> extract task-relevant information with retained raw evidence; compress or avoid unnecessary movement and processing. Saved electricity is avoided consumption; not generation. Recover physical heat only with an instrumented heat-recovery system.
- CPU/Q5 branch -> expose a stable software capability interface first. If profiling proves a bottleneck, implement a hot path in Rust/C++ or a DPU, then consider silicon. No speculative physical CPU is a dependency.

Prior source identifiers supplied in the research review: Allen Resonator master thesis (libfile_449db0e20d5881918f810aeacd9f974a), GTA-Effect (libfile_c95e61ed03608191a0144d857bbb8180), data-centre supercollider (libfile_c8a13bb2c4448191a97368f021c05a60), Q5 notes (libfile_e2e48fc733d081918131351d86f7817f), Laser Array and Mirror Technology (libfile_4f41808026a48191b9028b194c1022ca). These are research ancestry, not validation of commercial performance or novel physics.

## 6. Integration, not reinvention

Use existing components where they solve the problem. Production candidates: gRPC/Protocol Buffers for typed cross-language APIs, existing customer streaming infrastructure or NATS JetStream for durable delivery, OpenTelemetry for metrics/traces/logs. Protocol choices are candidates rather than requirements. Build connectors to existing systems rather than enforcing a new ecosystem. Existing delivery and compression systems are prior art, so the differentiation to validate is cost-aware coordination of exact local reduction, retrieval, evidence, capabilities, quality and bypass, not the claim to have invented distributed computing.

References (documentation, consulted December 2026):
- https://grpc.io/docs/what-is-grpc/introduction/
- https://docs.nats.io/concepts/jetstream
- https://opentelemetry.io/docs/concepts/signals/

## 7. First product and development order

1. Reference data plane: versioned envelopes, durable local store, exact query/retrieval, gzip baseline, adaptive response selection, Python and Node TCP clients. Implemented as v0.2, loopback only.
2. Evaluation kit: replay sanitized real workloads with strong incumbent baselines (including upstream preaggregation, dedup, compression, and existing caches); measure bytes over all boundaries, per-result correctness, CPU time, memory, latency at p50/p95/p99 and actual costs. Shadow mode collects but does not replace existing results.
3. Production single-site pilot: authenticated transport, strong identity, explicit deny by default, tenant isolation, encrypt/rotate keys, quotas/timeouts, audit export, schema lifecycle, isolated plugins and minimal capability permissions. Gate on security review, load and fault testing. External direct-path rollback, independent health checks.
4. Distributed site: partition ownership, replicated commit with an explicit durability contract, snapshot semantics, replay, idempotent receivers, failover, failure-domain isolation, backpressure, chaos tests. Expand from 16 to 64 to 256 to 1,024+ real worker processes/instances, report concurrency/hardware and actual failure recovery. No fabricated node scale.
5. AI efficiency: route deterministic and cached requests before model calls; compare model quality and total tokens, GPU time, model fees, including retrieval, validation, embeddings and false-route cost. Workload-specific quality evaluations and audit. No silent lowering of correctness for critical work.
6. Productization: packaging (container/VM/binary), non-root install, customer-controlled data, offline deployment mode, SDKs, configuration, migration, upgrade/rollback, observability dashboard, incident runbooks and support.
7. Optional accelerator and heat optimization: test power at the correct system boundary and report total energy per correct task. Only after a software proof and customer need.

## 8. Commercial gates

The first pilot is worth expanding only if it has all of: zero mismatches against an agreed deterministic contract, no lost required records through tested failures, a documented privacy/security boundary, acceptable tail latency, and meaningful measured *net* savings versus the customer's tuned baseline. A proposed workload gate is 80%+ uplink reduction on selected sparse telemetry, 20%+ total attributable cost improvement including overhead, and no critical correctness regression; these are targets, not claims. For broader workloads lower savings may be commercially sufficient. Report the distribution instead of a universal average. For AI tasks establish a quality floor with independent evaluations.

Commercial package concept: licensed self-hosted evaluator/runtime with per-site or usage-tiered licensing, customer data remains in customer infrastructure. Begin with a paid pilot if the buyer sees verified ROI; avoid speculative acquisition valuations. Maintain an IP provenance ledger, independently review prior art and commercial/licensing rights before disclosure.

## 9. Local TCP prototype results

Actual loopback framed applications bytes, 4-byte prefixes counted in both directions. Same gzip format and output tasks. 4,096 logical observation sources (64 scope groups) on one server process; not 4,096 computers. The direct path returns every record; auto returns exact summary and all requested and alert records. Ingestion isn't the same as cross-rack traffic: reported separately and also included in a second total. Ingest is identical raw JSON in both paths, not a tuned compressed ingest baseline. These synthetic workloads have known requested IDs; discovery traffic is not measured. Exact full-fidelity retrieval is direct.

| workload | query traffic reduction | ingest + query reduction | adaptive route |
|---|---:|---:|---|
| sparse telemetry | 97.488% | 34.727% | relay 64/64 |
| highly compressible | 69.152% | 0.701% | relay 64/64 |
| high alerts | 71.226% | 25.405% | relay 64/64 |
| all records requested | ~0% | ~0% | direct 64/64 |
| small records | 80.805% | 15.228% | relay 64/64 |

For full retrieval, the reported tiny 0.003% difference is just the shorter "auto" request string; no data-plane reduction. All benchmark exact-output assertions passed. Thirteen automated tests passed, including actual restart/commit/replay, authorization checks, batch rollback on conflict, direct selection and Node TCP interop. Results are in results/wire_benchmark.json and results/tests_v0.2.txt. No real cluster, workload trace, TLS, model calls, energy, production latency, or real costs measured. Some auto local runs are slower than direct. Server route decisions do not yet include overhead.

## 10. Explicit engineering risks

Loopback sample is not safe to expose remotely. One shared environment token and a prefix check are not tenant identity or production authorization. No encrypted transport, no per-tenant quota, no distributed replication. Single-threaded process; no throughput guarantee, bounded frame (16 MiB), record count cap per scope (512); large queries can fail at frame boundary. No snapshot protocol across cells. Raw evidence retention here has no lifecycle/compaction policy; production must manage storage costs and privacy. The SHA-256 digest is an integrity commitment, not an external signature or proof of immutable provenance. The manifest header must be paired with trusted retrieval, policy and independently checked evidence. Fault tests are on intact local disk only. Current v0.2 is a reference implementation, not a trusted commercial appliance.
