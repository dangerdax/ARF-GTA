# Consented, sanitized workload — shadow evaluation gate

**Pending:** the owner will provide a consented and sanitized dataset after synthetic proof. Do not fabricate a customer workload or claim a live shadow deployment.

Requirements before replay:
- Owner confirms permission for this exact use and sanitization; no personal/customer identifiers, source secrets/tokens, credentials, confidential site/location/asset names or private operational details.
- Retain an independent authoritative source snapshot and requested IDs; do not preprocess results to favor ARF. If conversion to observation.v1 is necessary, preserve a local mapping specification and its limitations.
- Preselect fidelity rules and tuned baseline; do not tune on the final evaluation slice. Keep input private and off Git unless separately authorized. Use local temporary databases; do not change any real source or live decision path.
- Run the same independent oracle and measure both paths, including extra mirror traffic/CPU. Zero fidelity mismatches required; report all outcomes including regressions.

Offline replay fixture shape (illustrative schema, not customer data):
```json
{"scopes":[{"scope":"cell-example","observations":[{"id":"example:1","scope":"cell-example","node":1,"seq":0,"value":900,"detail":"sanitized observation","type":"observation.v1"}],"requested_ids":[]}]}
```
```sh
python3 -m evaluation.shadow_replay --fixture /private/sanitized.json --output /private/report.json --confirm-consented-and-sanitized
```
Consent flag records operator confirmation; it does not certify sanitization. Output contains aggregate metrics, not scope IDs or raw samples. This is isolated **offline shadow-style replay**, not a live sidecar, field trial or production deployment. A controlled real stream and customer-tuned incumbent comparison require additional authorization and evidence.
