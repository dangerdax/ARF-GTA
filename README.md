# Adaptive Relay Fabric (ARF)

> **a18 research checkpoint:** [bounded connection resource guard and strict direct-origin HTTP admission](validation/a18/README.md). Opt-in monotonic phase deadlines, pending cap, strict bounded headers, controlled recovery; witnessed authorization unchanged and no live route override.

> **a17 research checkpoint:** [independently witnessed origin and bounded denial journal](validation/a17/README.md). Separate signed exact ACL approvals, retained checkpoint verification and recovery refusal when proof is missing. No automatic trust, no live route override.

> **a16 research checkpoint:** [mutual TLS origin admission, durable revocation and redacted security journal](validation/a16/README.md). Opt-in certificate-bound grants, monotonic policy state and verified exact transfers; no live route override or commercial-security certification.

> **a15 research checkpoint:** [receipt-bound authenticated handshake and TLS peer identity](validation/a15/README.md). Both signed roles, one-use challenges, receiver-local and verifier replay protection, evidence-bound shadow learning. No live route override.

> **a14 research checkpoint:** [bounded recursive stage-cost digital twin](validation/a14/README.md). Verified timing, drift quarantine and conservative shadow feedback; held-out twin abstains and does not beat static. No live route override.

> **a13 research checkpoint:** [component-aware adaptive shadow recovery, risk frontier and measured trace qualification](validation/a13/README.md). Synthetic latency gates pass; traffic and measured replay gates fail. No live route override.

> **a12 research checkpoint:** [partial-feedback adaptive recovery and restored a8/a9 evidence](validation/a12/README.md). No live route override; performance gates remain open. Historical ARF-GTA names and package identifiers remain for compatibility.

> **Separate controlled download-optimizer engineering alpha:** [ARF-GTA Fusion 0.1.0a9](README_RELEASE_VERIFIED.md) adds verified-once dictionary binding, a prior-installation scan hint and bounded publisher pruning atop release/5, while retaining strict segmented delivery and conventional alternatives. It does not replace or change the original ARF v0.3 research protocol.

> **Research branch: adaptive cache/reference negotiation.** Preregistered experiment did not meet the go gates; production v0.3.0 unchanged. See [success/kill criteria](docs/ARF_NEGOTIATION_SUCCESS_CRITERIA_2026-12-17.md), [measured results](validation/2026-12-17/adaptive-negotiation/README.md) and [prior freshness results](validation/2026-12-17/fresh-broker/README.md).

**Principal researcher: Greg Thomas Allen (GTA)**  
**Current imported prototype: v0.3.0 | Preserved baseline: v0.2.0**

Adaptive Relay Fabric (ARF) investigates an adaptive intelligence data plane and information movement / computation placement coprocessor. It aims to minimize total cost per verified correct task while retaining local raw evidence and exact provenance. The local prototype supports exact deterministic reductions, direct and relay query modes, a cost-model interface, schema registry, in-process metrics and an offline shadow evaluator. The current live chooser still compares compressed response sizes.

ARF-GTA is an independent research program, not QuasarOS, a production security system, distributed cluster, AI inference service or energy-generation system. No public release or license grant is implied.

## Repository map

| Location | Purpose |
| --- | --- |
| [relayfabric/](relayfabric/) | Original v0.3.0 Python implementation |
| [adapters/](adapters/) | Node.js interoperability clients |
| [tests/](tests/) | Original and independent research tests; 57 passed |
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
