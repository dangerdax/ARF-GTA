"""Render report with measurements read directly from archived evidence."""
import json
from pathlib import Path
import re
D=Path(__file__).parent
sc=json.loads((D/'scorecard.json').read_text())
log=(D/'regression.log').read_text()
tests=re.search(r'Ran (\d+) tests',log).group(1) if 'OK' in log else 'NOT PASSED'
lines=[
'# ARF-GTA Fusion v0.1.0a8 — Private Sprint 8 Evidence',
'**Date:** 2026-12-18 | **Status:** controlled engineering alpha; NOT general release, NOT universal superiority.',
'## Executive record',
'The new signed release/5 representation retains the release/4 publisher provenance and bounded pack format but checks local eligibility per immutable window. A local missing, truncated or damaged window can fetch a verified raw target range BEFORE requesting its patch. Network authorization, TLS, range and integrity failures do not downgrade. Release/4 strict semantics and all conventional modes remain available. No change to the original ARF data plane.',
f'Final regression: {tests} tests. Primary and holdout: {sum(r["oracle_passes"] for r in sc)} exact independently compared target artifacts; {sum(r["warm_seed_passes"] for r in sc)} independently compared warmed installations.',
'Automatic and forced comparison gates below are unchanged from the locally committed PROTOCOL.md (14e398d). Small-sample medians, not significance tests. Measurements use the DEPLOY_MULTIPROCESS / Fusion HTTPS boundary: separate client/server processes, signed TLS, app pacing (not a real WAN). Forced window/exact is an ablation across that same boundary, NOT an ALG_INPROCESS CPU benchmark. All arms have the same signed release metadata. HTTP body bytes exclude TLS and HTTP framing overhead; exact cmp is outside timed region.',
'## Automatic selection',
'Paced favorable workloads: require >=20% lower wall time and >=80% fewer HTTP body bytes against the fastest forced conventional mode. Other rows: require <=1.10x no-reference automatic wall time, and an unrelated release must prune the reference pack. The fastest conventional baseline is selected by median wall time, so its byte count is that mode’s count (not the minimum across modes).',
]
for result in sc:
    lines.extend([f'### {result["mib"]} MiB / seed {result["seed"]} / {result["rounds"]} rounds',
         f'{result["oracle_passes"]} exact outputs. Automatic gates **{result["gates_passed"]}/{result["gates_total"]}**; forced reference ablation gates **{result["algorithm_gates_passed"]}/{result["algorithm_gates_total"]}**.',
         '| Workload | Link | Auto selection | Auto / fastest conventional wall ms | Body bytes auto / conventional | Auto / no-ref wall | Gate |',
         '|---|---|---|---:|---:|---:|---|'])
    for x in result['rows']:
        profile=x['profile'].replace('fast-loopback-','fast ').replace('paced-','paced ').replace('-nodelay','')
        lines.append(f"| {x['case']} | {profile} | {', '.join(dict.fromkeys(x['selected']))} | {x['auto_ms']:.1f} / {x['conventional_ms']:.1f} ({x['fastest_conventional']}) | {x['auto_http_body_bytes']:,.0f} / {x['conventional_http_body_bytes']:,.0f} | {x['wall_ratio_vs_no_reference_auto']:.3f}x | {x['gate']} |")
    lines.extend(['','Forced same-manifest window / strict (lower ratio is better). Gate requires identical HTTP body bytes, no whole-base preflight, and both lower wall and CPU medians.',
         '| Workload | Link | Wall | Client CPU | Same body | No preflight | Gate |','|---|---|---|---:|---:|---|---|---|'])
    for x in result['matched_reference']:
        profile=x['profile'].replace('fast-loopback-','fast ').replace('paced-','paced ').replace('-nodelay','')
        lines.append(f"| {x['case']} | {profile} | {x['wall_ratio']:.3f}x | {x['cpu_ratio']:.3f}x | {x['same_body_bytes']} | {x['no_preflight']} | {x['gate']} |")
    lines.append('')
lines.extend(['## Publisher cost (not included in client timings)',
    'Conventional publication uses the same independent encodings without generating a segment pack. Reference pruning can still cost publication CPU even when no pack survives.',
    '| Size | Case | Retention | Reference / conventional publication wall | CPU ratio | Reference / conventional stored logical bytes |','|---|---|---|---:|---:|---:|'])
for result in sc:
    raw=json.loads((D/result['file']).read_text())
    for case in raw['cases']:
        a=case['publication'];b=case['conventional_publication']
        lines.append(f"| {result['mib']} MiB | {case['case']} | {a['segment_status']} | {a['wall_ns']/b['wall_ns']:.3f}x | {a['cpu_ns']/b['cpu_ns']:.3f}x | {a['stored_logical_bytes']:,} / {b['stored_logical_bytes']:,} |")
lines.extend(['## Physical capacity','Actual physically allocated pseudorandom bytes, eight 16 KiB changes. The same release/5 pack and local prior are used for strict and window modes; fresh client process for each; independent cmp. Single matched pair at each size, not a repeated median.',
              '| Size | Mode | Wall s | Client CPU s | Client RSS MiB | HTTP body bytes | Base preflight s | Requests |','|---|---|---:|---:|---:|---:|---:|---:|'])
capacity_notes=[]
for p in sorted(D.glob('capacity-*gib.json')):
    d=json.loads(p.read_text())
    for m in d['comparison']:
        c=m['client'];s=c['decision']['segments']
        lines.append(f"| {d['mib']/1024:g} GiB | {m['forced_strategy']} | {c['wall_ns']/1e9:.3f} | {c['cpu_ns']/1e9:.3f} | {c['peak_rss_kib']/1024:.2f} | {c['http_body_bytes']:,} | {s['base_check_ns']/1e9:.3f} | {c['requests']} |")
    capacity_notes.extend([f"{d['mib']/1024:g} GiB physical input/output allocation: {d['physical_source_bytes']:,}/{d['physical_output_bytes']:,} bytes. Base publication {d['base_publication']['wall_ns']/1e9:.2f}s, reference publication {d['update_publication']['wall_ns']/1e9:.2f}s and {d['update_publication']['stored_logical_bytes']:,} stored logical bytes; manifest {d['update_publication']['metadata_bytes']:,} bytes."])
lines.extend(capacity_notes)
if not list(D.glob('capacity-*gib.json')):lines.append('Not yet completed.')
lines.extend(['','## Production and integrity','- Nine dedicated window-addressed regressions: exact/no preflight, corruption before patch request, truncated/missing prior, staged resume, raw tamper, pack tamper, dual ACL denial, post-read mutation, version/metadata and guard constraints. The original guard fixture did not trigger its intended stress case; initial failure archived and fixture corrected without changing gate or guard. Existing 144 tests retained.',
'- Public a7 CI audit: [run 50275041582](https://github.com/dangerdax/ARF-GTA/actions/runs/50275041582) passed Python 3.11 and 3.12, failed 3.13 due to X.509 test fixture lacking Authority Key Identifier. Reproduced the identical failure on native Python 3.13 locally, then added CA/leaf subject and authority key identifiers and leaf digital-signature key usage. Strict actual TLS health handshake on Python 3.13 passed after the fixture-only correction; no production TLS flag changed. Full 3.13 suite still unverified (zstandard dependency absent for system 3.13 in sandbox); no a8 remote CI because user requested privacy. Primary, holdout and 1 GiB benchmarks used the prior fixture on Python 3.12; 2 GiB used corrected fixture. No change to delivery code or body-byte accounting between experiments.',
'- Wheel build, inspection, isolated installed CLI and SBOM/checksums: see wheel logs and packaged dist files. Alpha only; no deployment or installer maturity claim.',
'## Weakness-led next sprint',
'1. **Reduce duplicate local-window SHA work.** The new path verifies a patch dictionary before request, then the existing decoder checks the immutable dictionary digest again. Measure a separately reviewed private verified-buffer decoder path, preserving independent signed encoded and target checks; strict mode unchanged. Pre-register matched timing, exact outputs, mutation/forgery/fault gates. Profile CPU decomposition in-process and end-to-end separately.',
'2. **Selection robustness.** Investigate decision errors versus each forced strategy, not only the no-ref auto gate. On fast links tuned forced baselines may still beat auto; same-mode variability can exceed 10% even with identical choices and bodies. In the 48 MiB shifted paced fixture CDC-zstd was estimated at 0.264s vs window-reference 0.356s (4 versus 1 data requests for window vs CDC). The selected CDC path had the lower forced median wall (458ms vs 642ms); auto nevertheless failed the favorable gate, and same-mode no-ref wall varied. Do not automatically classify this as a bad decision: batching/CPU and measurement repeatability need improvement. Add repeat counts, randomized paired ratios with confidence intervals, independent host replication and stable CPU affinity where feasible. Never revise thresholds after observing failures.',
'3. **Shift and mixed updates.** Profile bounded dictionary grouping and cross-window matching; compare per-window raw fallback vs whole/CDC with controlled corruption rates. Optimize memory/capacity only when exact/recovery gates stay green. Investigate a bounded publication prefilter for unrelated inputs: currently pruning a pack still pays substantial encoder cost.',
'4. **Real software workload and other tools.** Compare real versioned release artifacts to optimized HTTPS, Zstd+rsync/delta delivery, zchunk or content-addressed image distribution under matched trust and recovery boundaries, with actual WAN and concurrent load. No competitor superiority claimed from synthetic fixtures.',
'5. **Production hardening.** Trusted cross-signer historical provenance, authorization boundaries and revocation during active transfers; outside security review and fuzzing; CI on supported OS/Python matrix; runtime dependency hash locks, reproducible signed builds, license/commercial rights clearance, observability, rollback and customer pilot. Physical 10/50 GiB remains unverified; sandbox has 19 GiB free and multiple full files needed.',
'## Reproduce',
'Commands from checkout, each run in isolation. See PROTOCOL.md and raw JSON/logs.',
'```bash',
'python -m unittest discover -s tests -q',
'V=validation/2026-12-18/fusion-window-addressed',
'python -m fusion_release.adaptive_bench --window-trials --warm-prior --mib 24 --rounds 3 --seed 714019 --pack-savings-pct 8 --only sparse-random-update shifted-mixed-update unrelated-compressible --output "$V/matched.json"',
'python -m fusion_release.adaptive_bench --window-trials --warm-prior --mib 48 --rounds 2 --seed 814037 --pack-savings-pct 8 --only sparse-random-update shifted-mixed-update unrelated-compressible --output "$V/holdout.json"',
'python "$V/summarize.py"',
'python -m fusion_release.segment_capacity --window-trials --mib 1024 --seed 1457283 --work-dir /path/with/free/space --output "$V/capacity-1gib.json"',
'python -m fusion_release.segment_capacity --window-trials --mib 2048 --seed 1457284 --work-dir /path/with/free/space --output "$V/capacity-2gib.json"',
'```',
'Source, preregistered thresholds, trial medians and raw timings are kept in the private prototype. Public a7 draft PR #2 and main remain unchanged at the user’s request.'])
# Separate prose from headings and tables; keep table row runs contiguous.
out=[]
for line in lines:
    if out and line and (line.startswith('#') or (line.startswith('|') and not out[-1].startswith('|')) or (out[-1].startswith('|') and not line.startswith('|'))):
        if out[-1]!='':out.append('')
    out.append(line)
(D/'README.md').write_text('\n'.join(out)+'\n')
