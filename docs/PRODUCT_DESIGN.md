# Allen Relay Fabric — adaptive intelligence data plane
**Product design v0.3 • Greg Allen's standalone product initiative • December 2026**

Status: architecture proposal plus a runnable local reference prototype (v0.3).  
Not a production product, patent claim, performance guarantee, or affiliation with QuasarOS.  
No universal reduction is claimed. The working name has not been checked for trademark clearance.

**v0.3 delta summary**
- Multi-factor cost model and cost-aware routing
- Explicit external `force_direct` bypass
- In-process metrics + metrics operation
- Schema registry and version tags
- Shadow evaluation kit
- Full technical SPEC and ROADMAP

---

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
| Content-addressed evidence | Reference unchanged data, pull exact records | Scoped IDs, digest verification; implemented locally |
| Exact reduction | Aggregate locally before crossing a boundary | Only supported count/sum/min/max/threshold/manifest; implemented |
| Delta / cache | Reuse known state; send changes | Versioned cache keys; proposed |
| Capability routing | Python, Rust, Go, C++, JavaScript, Java, etc. cooperate | Schema and declared effects; Python and Node tested |
| Model selection / context retrieval | Avoid repeated expensive inference and large prompts | Prefer deterministic work where valid; proposed |
| Budget / damping | Reduce retries, runaway agent calls and queue amplification | Admission and bounded rate/queue demonstrated |
| Adaptive route | Direct passthrough whenever relay is not beneficial | Cost-aware + force_direct; implemented |
| Durable events / replay | Recover after failures without inventing results | Local SQLite tests; replicas proposed |
| Energy telemetry | Track joules and useful throughput, not just bytes | Read-only measurements; not implemented |
| Hardware accelerator | Improve CPU overhead where profiling justifies it | Software ABI first; not implemented |
| Heat-recovery branch | Assess actual useful waste heat | Independent thermodynamic validation; not a data-to-electricity claim |

## 4. Adaptive policy and optimization target

The correct unit is **cost per correctly completed task**. For a path p, estimate

`J(p) = network_cost + compute_cost + model_cost + storage_cost + retry_cost + amortized_platform_cost`.

A deployment may also constrain energy, latency, service-level objectives and budget. Do not add unlike units without converting them to a defined objective or constraints. Choose lowest measured J only among feasible routes (authorized, verified, availability and deadline constraints satisfied). Use confidence ranges and an overhead margin; otherwise take the conventional direct path. Always require exact evidence for audit/critical requests. A failed integrity check is an error, not permission to bypass security.

Version 0.3 chooses on the multi-factor cost model (default weights still dominated by compressed response bytes) with a 5 % minimum relative improvement. `force_direct` gives the client or gateway a hard external override. Direct mode in this prototype sends all source records plus the same exact summary; auto returns the same summary and all alerts / requested records, or direct. A request for all records selects direct.

## 5. Engineering links to prior research

From the prior Allen Resonator and GTA-Effect research, carry forward the organizing intuitions rather than unvalidated physics claims:

- Recursion/self-similarity → bounded hierarchy and repeatable aggregation contracts
- Resonance → identify reusable repeated patterns; deterministic deduplication and caching
- Polarity → signed control signals, priorities, positive/negative feedback
- Damping → admission, retry limits and congestion backoff
- Extraction → extract task-relevant information with retained raw evidence; saved electricity is avoided consumption, not generation
- CPU/Q5 branch → expose a stable software capability interface first

Prior source identifiers are research ancestry, not validation of commercial performance or novel physics.

## 6. Integration, not reinvention

Use existing components where they solve the problem. Production candidates: gRPC/Protocol Buffers, NATS JetStream, OpenTelemetry. Build connectors rather than enforcing a new ecosystem. Differentiation to validate is cost-aware coordination of exact local reduction, retrieval, evidence, capabilities, quality and bypass.

## 7. First product and development order

1. Reference data plane (v0.2 → v0.3) — **done**
2. Evaluation kit (shadow + real workload replay) — next
3. Production single-site pilot (auth, isolation, packaging, audit)
4. Distributed site (ownership, replication, chaos)
5. AI efficiency path (deterministic before model)
6. Productization (packaging, SDKs, runbooks)
7. Optional accelerator and heat optimization (only after software proof)

## 8. Commercial gates

The first pilot is worth expanding only if it has all of: zero mismatches against an agreed deterministic contract, no lost required records through tested failures, a documented privacy/security boundary, acceptable tail latency, and meaningful measured *net* savings versus the customer's tuned baseline. Report the distribution instead of a universal average. For AI tasks establish a quality floor with independent evaluations.

Commercial package concept: licensed self-hosted evaluator/runtime with per-site or usage-tiered licensing; customer data remains in customer infrastructure.

## 9. Explicit engineering risks

Loopback sample is not safe to expose remotely. One shared environment token and a prefix check are not tenant identity or production authorization. No encrypted transport, no per-tenant quota, no distributed replication. Single-threaded process; bounded frame and record limits. No snapshot protocol across cells. Raw evidence retention has no lifecycle/compaction policy yet. The SHA-256 digest is an integrity commitment, not an external signature. Fault tests are on intact local disk only. Current v0.3 is a reference implementation, not a trusted commercial appliance.
