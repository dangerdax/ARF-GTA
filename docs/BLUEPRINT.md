# Allen Relay Fabric — standalone product blueprint v0.1.0

**Working title • Private engineering draft • 2026-12-13 (client date)**  
Concept lineage: Greg Allen's recursive Möbius computing framework, Allen Resonator/GTA-Effect.  
Separate from QuasarOS; no assumption of shared code, legal ownership, deployment or commercial rights.

## 1 — Decide the direction

The sellable first product is a **data-centre intelligence/data-plane coprocessor**, delivered as a small deployable software component on ordinary servers. It intercepts only explicitly integrated workloads (not all network traffic), reduces unnecessary movement and duplicate computation, and returns exact evidence when authorized. Deploy initially as a user-space local service or sidecar; a machine-level agent or DPU is a later option, not required. This is not a general-purpose CPU replacement, a bootloader, or a way to turn abstract data into electricity.

Initial market: data-intensive AI orchestration and observability/telemetry between racks, sites, or agents with partially redundant context and tolerant, well-defined queries. Avoid gradient synchronization and other strict full-fidelity high-throughput compute fabrics until there is an actual advantage. Treat customer cost per completed valid task as the primary outcome, not byte reduction alone.

## 2 — Prior-work archaeology and disposition

The original research contains meaningful reusable design ideas, but its physical claims do not transfer automatically to software.

| Prior source / detail | Carry forward | Evidence boundary |
|---|---|---|
| [Gyro-Stabilized Allen Resonator master thesis V3](https://chatgpt.com/library?file_id=libfile_449db0e20d5881918f810aeacd9f974a&account_id=personal), Ch. 1.2, 3–6, 8–9, 11. Its front matter explicitly labels simulation/analogs and TRL 2–3; hardware validation remains future work. | Information infrastructure as a physical energy load; bounded damping, modular repeatable cells, energy recycling as separate track. | No net energy-generation, safety-lock, or high-Q hardware performance claim established by the file. Mathematical similarity alone is not proof of scalability. |
| [GTA-Effect Detailed Physics Breakdown](https://chatgpt.com/library?file_id=libfile_c95e61ed03608191a0144d857bbb8180&account_id=personal): forced oscillator, vortex ordering, damping and human heartbeat lock. | Software congestion control, token bucket, queue limits, bounded delegation, explicit authorized termination. | Acoustic tones (including 528 Hz) cannot by themselves enforce authority or create net power; no claimed universal frequency benefit adopted. |
| [Data-centre supercollider / ZPE](https://chatgpt.com/library?file_id=libfile_c8a13bb2c4448191a97368f021c05a60&account_id=personal): EHSP, waste heat, nested topology, black-hole analogy. | Rack-level modular hierarchy, resource ceilings, thermal reuse planning. | Do not apply gravitational mass, Hawking radiation, Casimir/ZPE expressions to a server as though it were a physical black hole. Net vacuum-energy extraction is not demonstrated. |
| [No-chip CPU notes](https://chatgpt.com/library?file_id=libfile_e2e48fc733d081918131351d86f7817f&account_id=personal), section 5: Q5 oscillator graph, five phase variables, interference readout. | Research alternative real graph topologies and local computational primitives. | Q5 has 32 vertices; it is distinct from the 8-way branching model. An optical reservoir is specialized; not a proven drop-in general processor. |
| [Laser Array and Mirror Technology](https://chatgpt.com/library?file_id=libfile_4f41808026a48191b9028b194c1022ca&account_id=personal): coupled-mode optics and phased optical control. | Longer-term evaluation of existing optical interconnects and photonic inference hardware. | Neither optical gain nor phase coherence by itself demonstrates net power generation or computing speed. No hardware optics build authorized here. |
| Prior May 25–26 conversations: recursive Möbius/tesseract, agent couriers, 8→64→512→4096 scaling, Oppenheimer/Tesla analogy. | Recursive hierarchy and verified feedback; benchmark branching factors rather than force a chosen geometry. | Original multi-example diagram was not recovered. No historical simulation validation was recovered. |

## 3 — Real physical framework: avoided work versus recovered heat

Information is physically represented; moving, storing and processing it consumes resources. Landauer's bound E >= k_B T ln(2) applies to logically irreversible erasure under ideal conditions. It does not say that compressing a file generates usable electricity. Do not multiply erased bytes by a speculative conversion factor and call it harvested energy.

Three separately reported outcomes:

1. **Avoided electricity** (kWh electrical): matched baseline energy minus candidate energy for the same correct delivered task, including CPU/GPU, networking, storage, memory and cooling boundaries.
2. **Useful exported heat** (kWh thermal): measured fluid mass-flow × specific heat × temperature rise, integrated over time, only when actually delivered to a heat consumer. Heat reuse and pump/heat-pump demand must be metered.
3. **Recovered electricity** (kWh electrical): metered output of an actual conversion device, minus auxiliary input if reporting net electrical recovery. An ideal heat-to-work limit for constant reservoirs is Q × (1 − T_cold/T_hot), temperatures in kelvin. Real equipment is below the ideal maximum. Without a measured converter, report unknown, not an implied credit.

Example ONLY: baseline = 100 kWh electrical, candidate = 90 kWh electrical, useful exported heat = 30 kWh thermal at 45°C and sink at 20°C. Avoided input is 10 kWh, heat export is 30 kWh thermal, theoretical reversible conversion ceiling ≈ 2.36 kWh electrical, actual electric generation unknown. Do not add these as three independent electricity savings. (Example implemented as a tested accounting helper.)

Waste-heat R&D can follow the DOE guidance: work with heat hosts, suitable temperature, cooling redundancy, and facility professionals. Do not alter critical cooling or power systems as a software experiment.

## 4 — Architecture

```mermaid
flowchart TD
  X[Source applications / rack telemetry / AI requests] --> C[Recursive cell: typed ingest and raw evidence journal]
  C --> D[Deterministic GTA-inspired courier: exact summaries and alerts]
  D --> F[Facilitator: scope and capability selection]
  F --> P[Python / Node / future Rust or Go workers]
  F --> A[Optional model provider adapter]
  P --> V[Verify result / commit evidence]
  A --> V
  V --> H[Recursive aggregation and authorized retrieval]
  H --> U[Consumer / existing data centre applications]
  V -. verified outcome and resource measurements .-> F
  H -. authorized request for evidence .-> C
```

Planes:
- Data: append immutable evidence locally, compact transfer, pull exact bytes by request, high-priority mandatory events not silently suppressed.
- Control: compatible capability discovery and cost/latency/locality scheduling; bounded queues, deadlines, cancellation, backpressure and admission control. No model on every message.
- Evidence: integrity hash is not authenticity. Authenticate identities, retain lineage (including versions and original inputs), record decisions, authorization, retries and completion with write-before-ACK.
- Energy: read-only host and facility telemetry, same-workload power measurement, cost attribution. Thermal recovery remains a separate physical project.
- Security: per-tenant isolated keys and storage, mutual authentication, least privilege, tenant-bound metadata and audit, scoped retrieval, quota/TTL, model output cannot grant privileges. Prototype scope checks are NOT authenticated identity; no network exposure.

Eight-way cells are a useful initial overlay: N=8^d leaf nodes at depth d, internal nodes (N−1)/7. A full point-to-point fanout could have N(N−1) directed relationships, but tree summaries are not semantically equivalent to all-to-all full data. Cross-links, redundancy, routing latency, congestion, extra messages and per-cell headroom must be counted. Compare against strong existing alternatives, not a straw-man all-to-all network. Branch factors 2, 4, 8, 16 and hypercube/mesh alternatives are candidates for measurement. Do not force 3/6/9 into a performance claim.

## 5 — Contract, couriers and facilitator

Prototype ASCII JSON event: type observation.v1; scope, event ID, integer node & sequence, bounded integer value, detail; SHA-256 over canonical serialized raw bytes. IDs are deterministic in test data, not a production namespace. The persistent local store rejects conflicting payloads under the same ID. Production needs tenant-qualified identity, schema/version management and authenticated local access.

Metadata summary: type summary.v1, scope, count, integer sum, min/max, alerts, threshold, manifest SHA-256. Recursive merging uses count and sum, not means of means. Consumers can request an authorized manifest or raw record; exact bytes are verified on retrieval. Summaries are only exact for defined aggregate queries; arbitrary questions may require raw data. A timeout, stale summary or omitted input must stay unknown.

Couriers are deterministic on hot path. Alerts are forwarded with original evidence. Optional AI agents handle complex interpretation, not routing every packet. Facilitator selects permitted compatible capabilities using measured cost, availability and locality (prototype: configured cost and health only). AI may propose a new route, but deterministic policy controls execution. Repeated delegation must not mint new budgets. The admission limiter models GTA-inspired damping using a refill rate, capacity and bounded queue; v0.1 uses a local in-memory token bucket with explicit rejection, no durable cross-agent quota yet.

Python ↔ Node uses real JSON-line subprocess communication and byte-equivalent summary results. Future deployment uses versioned Protobuf/gRPC, interest-based NATS/JetStream or an equivalent transport, WebAssembly interfaces for portable bounded plugins, and possibly A2A for third-party agent communication. Use interoperable standards where sufficient; the differentiating IP must be a concrete measured method, not claiming ownership of the standards.

## 6 — Evaluation design (no marketing claims from assumptions)

The included benchmark counts actual serialized application bytes at a modeled cross-cell link. Both paths send identical original observations to be retained (baseline centrally; relay locally) and answer the same exact aggregate query plus predefined raw retrievals. Raw baseline and gzip level 6 baseline are each paired with the same encoding/compression on the relay side. All scopes, cell summaries, alert payloads and non-overlapping fetch requests/responses are accounted at that modeled boundary; physical transport, discovery, replicas, ACKs, encryption, databases, local fanout are not counted. Consumers know requested IDs in the synthetic workload. All original records are retained and hash-checked; no information is fabricated. Full retrieval is deliberately tested, and overhead can exceed direct sending.

Target workloads: structured monitoring, repeating/stable data, small events, high alert load, and complete raw retrieval. Report where compression-only baseline is strong. Select a direct mode when summaries+pulls cost more; do not hide the failures. Design automatic selection using observed fetch ratio and byte costs; v0.1 implements and tests a standalone direct-path selector but does not wire it into the benchmark or an operational transport.

Proposed gates (not measured production results):

| Gate | Requirement | Evidence |
|---|---|---|
| Traffic | 80–95% less cross-boundary traffic on declared relevant workloads versus strong compressed/batched baseline; no universal quota | Reproducible payload + actual link counters, including retrieval, discovery, retries, replication and encryption |
| Accuracy | Exact results for defined aggregates; every requested ID resolves hash-identical or explicit error; no silent missing alerts | Ground-truth fixtures, corruption and out-of-order injection; domain evaluation for lossy AI summaries |
| AI cost | 30%+ fewer paid tokens/model costs for equivalent verified outcomes; target, not assumed | Same providers/tasks, measured input/output token bills, latency, exactness and human evaluation |
| Resilience | ACK only after durable receiver acceptance; duplicate suppression; no acknowledged loss under declared fault model | Forced process kill, network partitions, disk loss with replicas, restore-and-replay, crash matrix |
| Scale | 64→512→4096→32768 logical sources then distributed real processes and racks | Load test duration, p50/p95 latency, throughput, CPU, storage, tail failure rate |
| Interop | Two languages first, at least three in production | Contract test; unknown field policy, version compatibility, type and authorization negatives |
| Power | Lower energy per verified completed task than strong baseline | Metered same hardware, workload, temperature, time window; account for overhead and uncertainty |
| Adoption | Integrate without replacing GPU/CPU applications; reversible read-only pilot | Deployment rollback, no silent workload changes, operational review |

The current code verifies local invariants, a real abrupt subprocess exit after local commit, and synthetic byte reductions. It does NOT meet all the above gates. No real model API costs, facility energy savings, external network throughput or DPU execution are measured.

## 7 — Commercial product stack / branching options

**First product (standalone): Allen Relay Fabric.** Small local service with a licensed core router/courier, adapters and audit. Existing server architecture remains unchanged. Choose a documented workload where traffic can be summarized without quality loss; e.g., multi-agent status and rack telemetry. Sell measured benefit rather than universal claims.

**Next product: software accelerator.** Deploy a production agent/runtime; add provider context caching, deterministic routing, batching, and cost/energy-aware placement. A buyer should be able to run evaluation without migrating a whole stack. Add a conservative bypass mode and pre-negotiated retention.

**Third branch: DPU/SmartNIC acceleration.** Existing programmable infrastructure processors offload network, storage and security functions. After real profiling of relay overhead, port appropriate deterministic tasks (not speculative physics) to hardware SDKs with vendor and facility support. No need to design silicon initially.

**Separately gated energy branch: Allen Resonator research.** Real heat metering and commercial heat reuse first, then compare approved conversion technologies and controlled low-risk bench research with independent physicists/engineers. Claims of ZPE or universal resonance are excluded from revenue case. No high-power construction instructions or live facility changes are in scope.

**Later speculative branch: photonic/oscillator processing.** Test a numerically simulated Q5 or other graph reservoir against CPU/GPU baselines on a narrow signal task. Hardware is a distinct funded research effort needing validated measured power, accuracy and timing; not dependency of first product.

## 8 — 90-day decision plan (illustrative milestones, not a guarantee)

1. Now: local prototype + bench methodology + negative cases; freeze v0.1 artifacts and establish IP provenance. 
2. Weeks 1–3: choose actual representative workload + strong baseline; add reliable local network transport, explicit manifests, acknowledged replay, authenticated identity, baseline/direct bypass and traces.
3. Weeks 4–6: add distributed nodes/real workload, bounded queue overload tests, verify strict event semantics, token/cost counters, actual bandwidth and latency.
4. Weeks 7–10: establish reproducible 4K-source run under declared fault matrix, compare compressed baseline and router variants, test provider/adapters/cost with user approvals.
5. Weeks 11–13: controlled read-only evaluation on suitable hardware, electricity metering, buyer-facing evidence packet, legal IP review and license evaluation. A data-centre production install is a separate decision.

Milestone stop/go: if strong baselines beat the fabric on intended use cases, narrow to exact telemetry queries, caching or defensible query specialization rather than chase larger numbers. If model cost falls but accuracy drops, reject the configuration. If host energy rises, do not claim energy savings from bytes.

## 9 — External verification and existing work (not market or patent clearance)

- IEA, Key Questions on Energy and AI: https://www.iea.org/reports/key-questions-on-energy-and-ai/executive-summary — 485 TWh in 2025 to about 950 TWh projected in 2030.
- Bérut et al. (2012), Nature, experimental verification of Landauer's principle: https://www.nature.com/articles/nature10872 — information erasure has a thermodynamic lower bound; not free energy.
- Wilson et al. (2011), Nature, observation of dynamical Casimir effect: https://www.nature.com/articles/nature10561 — driven experimental phenomenon, not evidence that a software topology harvests vacuum energy.
- US DOE, Best Practices Guide for Energy-Efficient Data Center Design (2024), section 7: https://www.energy.gov/sites/default/files/2024-07/best-practice-guide-data-center-design.pdf — physical waste heat reuse and cooling redundancy.
- NVIDIA BlueField DPU platform: https://www.nvidia.com/en-in/networking/products/data-processing-unit/ — an established hardware-offload category, possible deployment target and competition.
- NATS leaf nodes: https://docs.nats.io/learn/topologies/leaf-nodes; JetStream: https://docs.nats.io/concepts/jetstream — routing/replay foundation, not proprietary.
- Protocol Buffers: https://protobuf.dev/overview/; gRPC: https://grpc.io/docs/what-is-grpc/introduction/ — common typed structures and cross-language calls.
- WebAssembly Component Model: https://component-model.bytecodealliance.org/design/why-component-model.html — component interface interoperability.
- A2A: https://a2a-protocol.org/ — existing agent communication and interoperability; compare rather than claim same functionality as novel.
- CIPO software IP: https://ised-isde.canada.ca/site/canadian-intellectual-property-office/en/intellectual-property-rights-software-canada — novelty and patentability require specialist review; avoid premature public disclosure.

## 10 — Licensing and sale decision

Keep source, package provenance, tests and invention notebooks independently versioned; no QuasarOS runtime dependency or shared code in v0.1. Document rights in pre-existing inventions and code before any transfer rather than assuming a separate package establishes separate legal title. Seek a qualified Canadian IP adviser before public release, patent filing or licensing; no open-source license applied here. Offer isolated controlled evaluations, non-exclusive or field-of-use licenses only after value is shown, with scope, retention, support responsibilities and risk reviewed. Do not promise universal adoption, a fixed valuation, guaranteed efficiency or energy generation.

## 11 — v0.1 observed local results

Final run: Python 3.12.16, Node.js 24.24.0; 11 local unit/integration tests passed. 25 benchmark configurations spanning 8, 64, 512, 4096 and 32768 logical sources. Every benchmark reported exact aggregate agreement and retained record integrity. A real Python-to-Node subprocess invocation returned the same summary and manifest hash as Python, and a real process exit after SQLite commit retained the unacknowledged message. These are local research checks, not production validation.

| Sources | Synthetic workload | Plain direct baseline saved | Gzip direct baseline saved |
|---:|---|---:|---:|
| 4,096 | telemetry | 97.81% | 97.72% |
| 4,096 | compressible | 97.81% | 75.54% |
| 4,096 | high_alert | 71.31% | 71.37% |
| 4,096 | full_retrieval | -5.18% | -0.93% |
| 4,096 | small_records | 95.08% | 86.65% |
| 32,768 | telemetry | 97.80% | 97.70% |
| 32,768 | compressible | 97.80% | 75.43% |
| 32,768 | high_alert | 71.26% | 71.31% |
| 32,768 | full_retrieval | -5.18% | -0.92% |
| 32,768 | small_records | 95.06% | 86.61% |

Negative means relay is worse. No real network, full-fidelity distributed workload, energy or paid model cost measurements. A meaningful next experiment is an actual cross-process/network deployment with transport counters, direct/bypass policy, real representative agent traffic, and comparable outcome quality.
