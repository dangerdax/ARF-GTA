# ARF-GTA | Allen Relay Fabric

**Principal researcher: Greg Thomas Allen (GTA)**  
**Engineering baseline: v0.2.0 — standalone local research prototype**

Allen Relay Fabric (ARF) investigates an adaptive intelligence data plane and information movement / computation placement coprocessor. It aims to minimize the total cost of completing a verified correct task, while retaining local raw evidence and exact provenance. Today, the local prototype chooses between direct and relay query responses according to actual gzip response size and a minimum 5% improvement threshold.

ARF-GTA is an independent research program, not QuasarOS, a production security system, distributed cluster, AI inference service or energy-generation system. No public release or license grant is implied.

## Repository map

| Location | Purpose |
| --- | --- |
| [relayfabric/](relayfabric/) | Original Python v0.2.0 implementation |
| [adapters/](adapters/) | Original Node.js interoperability clients |
| [tests/](tests/) | Original automated test suite |
| [results/](results/) | Original synthetic benchmark and test logs |
| [docs/PRODUCT_DESIGN.md](docs/PRODUCT_DESIGN.md) | v0.2 product architecture and boundaries |
| [docs/BLUEPRINT.md](docs/BLUEPRINT.md) | Original v0.1 blueprint and research lineage |
| [research/](research/) | Doctoral-style research blueprint, historical archives and source provenance |
| [validation/](validation/) | Fresh reproduction evidence, separate from original results |
| [commercialization/](commercialization/) | Illustrative revenue scenarios and commercial validation plan |
| [intellectual-property/](intellectual-property/) | Confidentiality and evidence-led IP review register |
| [ROADMAP.md](ROADMAP.md) | Proposed engineering milestones and exit criteria |
| [SECURITY.md](SECURITY.md) | Local-prototype security limits and pilot hardening plan |

## Reproduce

Python 3.11+; optional Node.js 20+ (required to exercise Node interoperability tests).

```sh
python3 -m unittest discover -s tests -v
python3 -m relayfabric.wire_benchmark --nodes 512 4096 --output results/recheck.json
```

For service startup, protocol notes and the original project instructions, see [the unchanged v0.2.0 README](docs/BASELINE_README_v0.2.0.md). Do not expose the loopback protocol to an untrusted network.

## Evidence boundaries

- Measured evidence: synthetic, single-process local benchmark; framed gzip application-message sizes; exact-output assertions; restart and local interop tests.
- Not demonstrated: real customer savings, distributed coordination, AI inference/token savings, power reduction, production security, hardware acceleration or commercial revenue.
- Proposals and revenue models are hypotheses, not measured outcomes or booked sales.

Preserve original release artifacts and document all changes. See [source provenance](research/SOURCE_PROVENANCE.md) and [reproduction evidence](validation/2026-12-17/README.md).
