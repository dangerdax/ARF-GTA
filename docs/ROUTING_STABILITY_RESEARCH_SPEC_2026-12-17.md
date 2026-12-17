# Routing stability — corrected deferred research specification

**Status:** specification only; intentionally not implemented or merged. Based
on Greg's supplied hysteresis, breaker and logging proposals. Stabilizing an
uncompetitive route does not demonstrate economic advantage. First establish
whether route/computation placement has a measurable benefit.

## Ordering and fault taxonomy

1. Validate authorization, scope and contract. Denials, malformed data,
   provenance/integrity failures and stale/mismatched snapshots fail closed.
   On integrity failure quarantine the affected relay, open its breaker and
   **do not mask the failure with same-request fallback**.
2. Explicit full/direct requirements bypass optimization. A genuine direct
   bypass is separately authorized and independently available without ARF.
3. Operator stop, relay transport/availability failures, excessive validated
   latency and overload can block relay. Optional automatic fallback only on
   allowed transport loss and independently verified complete direct evidence,
   consistent with the frozen fidelity contract.
4. Cost model and hysteresis select among feasible paths. Cost estimates must
   be finite and nonnegative, measured in a common objective unit; positive
   direct cost required for the ratio. Missing estimates prefer direct.
5. Verify the response against the request/snapshot and record outcome.
   Independently verified result rather than a label determines correctness.

## Hysteresis (deferred experiment)

Previous route is per authorized workload/capability, bounded in memory,
with documented eviction/reset. Cold start direct. Let R = relay/direct cost
and S = direct minus relay cost. Enter relay when R <= 0.92 and S >= gamma;
leave when R >= 0.97 or S < gamma. Example alpha .08, beta .03; not validated.
Gamma has the same units as the cost estimate, not bytes arbitrarily mixed
with milliseconds. Measure predicted error relative to actual on the same units
and use its *absolute deviation from 1*, not the raw actual/predicted ratio.
No tuning before both cost data and a comparable holdout set exist.

Optional stickiness: e.g., 12 eligible requests or 80 ms, **whichever expires
first**. Use logical request count and monotonic clock; locked only while both
limits remain unexpired. Invalid inputs/estimates, force/direct requirements,
breaker and degraded relay override stickiness immediately. Clear lock on
safety override; define reset semantics and do not count denied requests as
successful outcomes. No global route state across unrelated workloads.

## Breaker (deferred experiment)

CLOSED -> OPEN -> HALF_OPEN -> CLOSED, monotonic cooldown and bounded probe
budget. Relay-only outcome window; direct outcomes are not evidence of relay
recovery or degradation. Any failed or over-latency half-open probe immediately
reopens breaker; successful verified probes close after the exact configured
count; only count attempted relay probes, never direct responses. Distinguish
transport failures from integrity/authorization errors; latter are hard failures
regardless of sample size. Atomic probe reservation required before introducing
concurrency. Scope/capability-specific windows, bounded cardinality, explicit
operator kill/reset, no silent replay or downgrade.

Example research parameters: 100 relay attempts/window, 25 minimum samples,
8% transport error threshold, 25 ms p95 cap, 10 second cooldown, five probes;
measure before adopting. Empty/cold windows are not proof of relay health.
Require a trusted separate direct service to claim bypass availability.

## Measurement/logging

Per decision: monotonic receipt/duration, UTC timestamp for analysis,
pseudonymous correlation and workload, demanded mode, actual route, reason,
policy/config version, feasible estimates and objective units, relative/absolute
difference, state and lock before/after, breaker and probe transitions,
outcome class, successful framed request/response bytes, CPU separately,
latency and fidelity result. Use actual/predicted only for the same objective
and nonzero prediction; report missing instead of fabricating counterfactuals.
No observations, credentials or unnecessary IDs; bound retention, export only
consented sanitized aggregates. Measure logging overhead in both arms.
Counters/histograms low cardinality.

Evaluation: replay deterministic ordered traces (not randomized independent
queries alone) near decision boundaries and sudden changes; sweep parameters
on training then hold out seeds and workloads. Test false trips, hard failures,
transport-only verified fallback, scope isolation, force-direct override,
monotonic time and request lock boundaries, operator stop, exact half-open
recovery, latency and actual wire/CPU cost. Route flips per 1000 requests are
diagnostic, not the success objective. No live implementation until a cost
benefit and reliability requirements justify it.
