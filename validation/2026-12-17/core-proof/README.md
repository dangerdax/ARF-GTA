# Core proof experiment 1 — v0.3.0 frozen candidate

**Date:** 2026-12-17. **Protocol:** [fidelity contract](../../../docs/FIDELITY_CONTRACT.md).  
**Candidate:** unchanged imported ARF v0.3.0 at commit 4792428af97a014cc5fffcc54a150b5cd6989593.  
**Decision:** correctness demonstrated under these synthetic test conditions; total-cost advantage **NOT demonstrated** against the stronger tuned source.

## Evidence

32 automated tests passed (22 existing and 10 new test methods, including 18 oracle mutations, 12 randomized scopes, real socket protocol failure, restart/tamper, stale/denied responses, and independent bypass with ARF terminated and DB removed). 5,760 measured query outcomes across two seeded executions (2,880 per execution, 960 per arm per execution) passed the independent fixture oracle; warm-ups checked separately. Original code and release results unchanged.

Each workload used 4,096 logical observations, 64 scope groups, seed 2026 (primary run) or 2027 (replication), three measured queries per scope per arm. The primary run is shown first. Source full, source tuned and ARF auto query arms were interleaved in seeded order, with one warm-up per arm outside measured queries. Source and candidate ingest once each into separate durable DBs. All bytes include request and response application frames, not IP/TCP transport overhead. Times are measured client + handler CPU (mean per query), and p95 client elapsed latency.

| Workload | ARF vs full query byte saving | ARF vs tuned query byte saving | Tuned CPU ms/query | ARF CPU ms/query | ARF/tuned CPU | Tuned / ARF p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| telemetry | 97.472% | 0.000% | 0.953 | 10.572 | 11.09x | 1.44 / 13.24 |
| compressible | 68.689% | 0.000% | 0.885 | 5.133 | 5.80x | 1.26 / 6.07 |
| high_alert | 71.211% | 0.000% | 2.696 | 13.311 | 4.94x | 4.05 / 17.70 |
| full_retrieval | 0.003% | 0.000% | 7.936 | 12.967 | 1.63x | 11.69 / 18.50 |
| small_records | 80.420% | 0.000% | 0.541 | 1.604 | 2.96x | 0.78 / 2.26 |

The tuned SQL source returned the same application-frame byte count as ARF in all five workloads while using less measured CPU in every workload. ARF also had higher p95 latency in every workload. Under any nonnegative linear weighting of measured query application bytes and CPU with **positive CPU weight**, the tuned source is cheaper on these observations; even query bytes alone tie. Against full retrieval, byte savings alone are large for selective workloads but CPU is higher; an economic claim requires cost weights. This refutes an unconditional v0.3.0 cost superiority claim for the tested scenarios, not all future designs, workloads, deployments or cost models.

The additive-mirror comparison charges source ingestion + ARF ingress + ARF query (even before charging the incumbent's query during a full shadow run). Extra ingestion makes byte and CPU costs worse than the tuned baseline in every workload. Replacement costs are also reported separately, without claiming ARF is a drop-in replacement.

## Replication with a different seed (2027)

Same protocol and workload shapes; new deterministic content/alert/request seed, fresh independent processes and DBs. Not a new physical environment or an independent evaluator.

| Workload | ARF vs tuned byte savings | ARF/tuned CPU ratio | ARF vs tuned outcome |
| --- | ---: | ---: | --- |
| telemetry | 0.000% | 11.42x | Tuned source dominates |
| compressible | 0.000% | 6.47x | Tuned source dominates |
| high_alert | 0.000% | 4.88x | Tuned source dominates |
| full_retrieval | 0.000% | 1.65x | Tuned source dominates |
| small_records | 0.000% | 2.84x | Tuned source dominates |

The negative result reproduced in all five workloads. Replication raw JSON SHA-256: `01a1e165c9264e3155b8d0b4428b7310536daec508e22aa2a8a3c57eb9ea295b`.

## Next proof decision

- Do not add product features or promote a commercial savings claim based on these results.
- Profile existing ARF service and separate DB/validation/hash/serialization/gzip costs (the live auto path currently builds/compresses both responses; this is a code observation, not a measured causal attribution). Explore strictly small, fidelity-preserving elimination of redundant work only after isolating real cost drivers; rerun this exact protocol against frozen baselines and test on a withheld workload.
- Test the owner-provided consented, sanitized dataset in offline shadow replay; still pending. A real live stream, security, customer prices, energy, hardware and AI are outside this evidence.

## Artifacts and reproducibility

- [summary.csv](summary.csv): per-workload comparisons.
- [benchmark.json](benchmark.json): full metric aggregates and measurement boundaries.
- [benchmark.raw.json.gz](benchmark.raw.json.gz): losslessly compressed original JSON with individual observations of successful wire frames/timings, not raw workload content.
- [replication.seed2027.json](replication.seed2027.json) and [replication.seed2027.raw.json.gz](replication.seed2027.raw.json.gz): second seeded execution.
- [tests.txt](tests.txt): fresh test log.
- Commands: `python3 -m unittest discover -s tests -v` and `python3 -m evaluation.benchmark --nodes 4096 --repeats 3 --output my_proof.json`.
- Environment and clock definitions are in benchmark.json. Oracle calculation/verification CPU is reported separately; no per-task memory or full-host CPU measurements, price calibration, retries under network loss, or IP-level packet accounting were performed. No confidence intervals; two seeded runs in one local environment, not third-party replication.
- Offline shadow CLI completed a small synthetic smoke and refused to run without consent flag; no real user data evaluated.

Raw JSON SHA-256 (before gzip): `f020686648969af1fa2efbaf82745be056812253ffc31ec06f313e9916230b11`.
