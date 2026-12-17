# Evidence-local verified response assembly — pre-registered experiment
Greg Thomas Allen / ARF-GTA | 2026-12-17. Research branch only.
Parent ab2d0f9de83a4a6e54b44606ba7b9e261c9edb6e. No change to prior
negative results, product source, version, fidelity contract or independent
oracle. No adaptive policy tuning. This experiment asks whether avoiding
broker transfer, mirrored storage, re-reading and re-serializing verified
canonical evidence produces a practical efficiency advantage at source.
Ordinary source-local processing / JSON assembly is not claimed as novel.

## Arms and fairness
Each lane is an independently provisioned single authoritative SQLite
source, private key, consumer tokens, listener and process. Same class of
durable indexed projection, raw hashing for **every** record at every
pinned snapshot, authenticated row and scope seal, raw size checks,
scope ACLs, exact summary/manifest and full/selected record semantics.
Each lane receives initial and append data once; no mirror, broker, wire
references, cross-epoch cached verification or client-side reconstruction.
Every lane serves ordinary complete gzip JSON response with 4-byte frame.
All use gzip level 6, identical canonical encoding and no speculative
compression. All use the same snapshot capture of verified raw bytes
(no second SQLite read), scope-local selected record reuse and per-snapshot
deduplication of identical authorized response packets. No token crosses a
response. Forced direct validates and requires full, uncoalesced handling.
No successful read on a failed integrity/authorization/source check.

- **solo_canonical**: strong independent direct source with canonical
  assembly, one snapshot per request, no collection delay. Gives direct
  the same raw reuse as ARF. Separate bypass if the candidate is unavailable,
  provisioned identically in harness only, not a deployment mirror.
- **coalesced_object**: conventional source-local coalescing, exact
  selection on captured raw, decode union once then normal JSON encoding
  and gzip once per distinct authorized selected ID set/route.
- **coalesced_generic**: equally capable conventional coalescing with
  canonical JSON byte streaming via BytesIO, same reuse; strong anti-overclaim
  comparator. This is the **primary** comparator, not the object-only arm.
- **arf_canonical**: source-local coalescing with verified raw bytes spliced
  into canonical envelope using preencoded summary plus byte join; same
  coalescing, exact response and cache boundaries as conventional generic.

All coalesced arms use 2 ms bounded arrival window, max 32 demands, same
source-only collector; current raw and projection authentication shared in
one pinned read. No result reused across snapshots. Batch queue bounded,
individual response raw <=12 MiB and per batch <=64 MiB; source bound
<=12 MiB in this experiment; rejection rather than partial data. Solo and
coalesced endpoints remain separate. Force-direct means no coalescing;
independent direct endpoint is available as an explicit external path,
never silently retry on integrity failure.

## Fixed measurement design
New synthetic seeds 3101/3102 (not the earlier holdouts), same five workload
families, 128 records per family / two 64-record scopes, consumer counts 1
and 16. 56 initial, then 8 append. Six waves per scope/level:
burst1, burst2, staggered, post_append_burst1, post_append_burst2,
post_append_staggered. For each phase, 50% of consumers share first
demand, others use deterministic distinct sampled demands (full retrieval
all full). Each staggered multi-consumer wave releases consumers at 1 ms
intervals (controlled stagger, not open-loop production traffic).
Run waves sequentially; randomize arm order per matched wave and ingestion.
Same sealed fixture and demands, unique credential length, pinned
transactions, no concurrent write in measured wave. Concurrent writer
snapshot/failure tests separately. Repeat burst pairs are explicit
replicate measurements; report per-wave observations, p95 tails and
same-strategy repeat variation; no choosing the fastest run. All responses
independently verified against existing oracle; expected outputs use fixture
and append barrier only.

Measure actual successful query and ingestion TCP request+response frame
bytes (one leg, control/instrumentation frames excluded and disclosed),
source process CPU over quiescent control-barrier interval + client process
CPU once per concurrent wave, exclude oracle. Source stages separately
thread CPU: pinned verify/capture, summary/selection, object reconstruction,
response serialization or canonical assembly, gzip, plus request count,
distinct packets and snapshot count; process total includes unclassified
thread/accept overhead; stages diagnostic, not full attribution. Track
source max RSS (Linux KiB) and SQLite db/WAL/SHM/key bytes at end, not
continuous sampled memory. Ingestion includes both sides and charged
once per lane. Compare query and lifecycle; p95 individual wall latencies.
No economic dollar or energy claim.

## Frozen gates
Objective J = measured total CPU ms + actual application bytes / 65536
(illustrative same weight as prior; not monetary). Report all arms, seeds,
workloads, cohort sizes and phase types; no calibration or holdout tuning.
- Mandatory: zero mismatches; all previous 59 tests plus new tests pass.
  Fail closed for raw, projection/seal, stale append, missing evidence,
  unauthorized scope, cache/packet isolation, rejected write, unavailable
  source; explicitly exercise independent direct and forced full path.
  Compare canonical packet encoding byte equality across both encoders and
  normal JSON including quotes, backslashes and zero selected record cases.
- Engineering go: against coalesced_object, candidate overall query J
  <=0.95x, at least 2/5 workload J <=0.95x across both seeds combined,
  per-seed query J <=1.05x, candidate lifecycle J <=1.05x, overall p95
  latency <=1.15x, and actual query bytes equal. Report solo regime
  separately; if single-consumer J >1.10x solo_canonical, favor solo
  for this regime in research (no new policy here).
- Strong unique-advantage go: same engineering thresholds also satisfied
  against coalesced_generic, and demonstrated effect beyond ordinary
  coalescing/byte reuse. No claim of novelty solely from timing difference
  between two equivalent encoders. Report baseline/arm equivalence openly.
- Kill: any correctness failure; candidate lifecycle J >=1.10x generic;
  or no repeatable unique advantage against equivalently optimized ordinary
  source-local methods. Engineering optimization may still be useful even
  if architectural advantage is not demonstrated. No post hoc gate changes.
No real field data or production workload, sustained load, WAN, crash
consensus or security-grade key management claim. Entire valid DB rollback
or key compromise outside integrity boundary. Consent/sanitization still
required for next real-workload shadow gate.
