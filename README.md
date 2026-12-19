# QUASAR Q⁵ — Operation: 5D Computation

**Principal researcher: Greg Thomas Allen (GTA)**

Q5 is a standalone experimental computation runtime investigating dependency-aware activation, exact incremental computation, checkpoint retention and adaptive execution. It is distinct from ARF and QuasarOS.

## Q5 research status

The latest local research milestone is E09-B, a demand-driven native prototype. The pilot reported 2,304 exact query-batch checks across 144 executions, with no numerical mismatches. Localized workloads showed substantially fewer leaf computations, but aggregate fingerprint CPU regressed despite a lower median. These are preliminary local observations, not independent qualification or evidence of general superiority.

Next: compare eager and deferred activation across root queries, broad demand, changing workloads and equal memory budgets; qualify with sanitizers and independent conventional lazy-tree baselines.

The confidential master blueprint is excluded from this public documentation. Q5 is not a claim of physical extra-dimensional computation or production readiness.

---

# ARF-GTA | Allen Relay Fabric

**Principal researcher: Greg Thomas Allen (GTA)**  
**Current imported prototype: v0.3.0 | Preserved baseline: v0.2.0**

Allen Relay Fabric (ARF) investigates an adaptive intelligence data plane and information movement / computation placement coprocessor. It aims to minimize total cost per verified correct task while retaining local raw evidence and exact provenance. The local prototype supports exact deterministic reductions, direct and relay query modes, a cost-model interface, schema registry, in-process metrics and an offline shadow evaluator. The current live chooser still compares compressed response sizes.

ARF-GTA is an independent research program, not QuasarOS, a production security system, distributed cluster, AI inference service or energy-generation system. No public release or license grant is implied.

## Repository map

| Location | Purpose |
| --- | --- |
| [relayfabric/](relayfabric/) | Original v0.3.0 Python implementation |
| [adapters/](adapters/) | Node.js interoperability clients |
| [tests/](tests/) | Original 22 tests + independent evaluation tests; 32 passed |
| [evaluation/](evaluation/) | Independent contract oracle, tuned direct SQL source and controlled proof harness |
| [results/](results/) | Original captured and historical synthetic results |
| [docs/SPEC.md](docs/SPEC.md) | v0.3 technical specification |
| [docs/PRODUCT_DESIGN.md](docs/PRODUCT_DESIGN.md) | v0.3 product architecture |
| [docs/RESULTS.md](docs/RESULTS.md) | Original release evidence log |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Original proposed roadmap |
| [research/](research/) | Doctoral-style blueprint, version archives and provenance |
| [validation/](validation/) | Locally reproduced evidence and review caveats |
| [Core proof experiment](validation/2026-12-17/core-proof/README.md) | Independent verification and actual byte/CPU comparison; negative economic result |
| [commercialization/](commercialization/) | Illustrative revenue scenarios and validation plan |
| [intellectual-property/](intellectual-property/) | Confidentiality and evidence-led IP review register |
| [ROADMAP.md](ROADMAP.md) | Consolidated next engineering gates |
| [SECURITY.md](SECURITY.md) | Local-prototype security limits |

## Reproduce

Python 3.11+; Node.js 20+ to exercise JavaScript interoperability.

```sh
python3 -m unittest discover -s tests -v
python3 -m relayfabric.wire_benchmark --nodes 512 4096 --output results/recheck.json
```

See the [unchanged v0.3 release README](docs/RELEASE_README_v0.3.0.md) for startup and protocol notes. Do not expose the loopback protocol to an untrusted network.

## Evidence boundaries

- Measured: local synthetic framed gzip application-byte benchmark, exact-output assertions, restart and interoperation tests. See [fresh v0.3 results and verification limits](validation/2026-12-17/v0.3.0/README.md).
- Implemented interfaces, not yet independently validated as a real economic gain: cost model, in-process metrics, schema lifecycle foundation, shadow evaluator and force-direct query option.
- Not demonstrated: independent external bypass, real customer savings, distributed coordination, model-token/GPU savings, power reduction, production security, hardware acceleration or commercial revenue.
- Original v0.2 baseline is preserved in commit [4b78070](https://github.com/dangerdax/ARF-GTA/commit/4b780702ad6a466931d29b3175daec17dc373e37), the original archives, and [source provenance](research/SOURCE_PROVENANCE.md).

The independent proof experiment passed correctness on synthetic fixtures, but the tuned direct baseline matched ARF query bytes and required less measured CPU across all five workloads; a total-cost advantage is not demonstrated. See [fidelity contract](docs/FIDELITY_CONTRACT.md). No release source was changed.

Proposals and illustrative revenue models are not measured outcomes or booked sales.
