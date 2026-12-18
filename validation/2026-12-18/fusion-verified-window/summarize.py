"""Compute unchanged deployment gates and same-release implementation ablation."""
import json
from pathlib import Path
D=Path(__file__).parent
def summarize(path):
    doc=json.loads(path.read_text());rows=[];forced=[];auto_control=[]
    for c in doc['cases']:
        favorable=c['case'] in ('sparse-random-update','shifted-mixed-update')
        for profile,modes in c['summary'].items():
            a=modes['auto'];b=modes['auto-no-reference'];old=modes['auto-a8']
            best,conv=min(((k,v) for k,v in modes.items() if k in ('whole','whole-zstd','fixed','fixed-zstd','cdc','cdc-zstd')),key=lambda p:p[1]['median_wall_ns'])
            wall=a['median_wall_ns']/conv['median_wall_ns'];wire=a['median_http_body_bytes']/conv['median_http_body_bytes'];nonref=a['median_wall_ns']/b['median_wall_ns']
            gate=wall<=.8 and wire<=.2 if favorable and profile.startswith('paced') else nonref<=1.1
            if not favorable:gate=gate and c['publication']['segment_status']!='retained'
            rows.append({'case':c['case'],'profile':profile,'selected':a['selected'],'fastest_conventional':best,'auto_ms':a['median_wall_ns']/1e6,'conventional_ms':conv['median_wall_ns']/1e6,'auto_http_body_bytes':a['median_http_body_bytes'],'conventional_http_body_bytes':conv['median_http_body_bytes'],'wall_ratio':wall,'body_ratio':wire,'auto_vs_no_ref_wall_ratio':nonref,'gate':'PASS' if gate else 'FAIL'})
            auto_control.append({'case':c['case'],'profile':profile,'wall_ratio':a['median_wall_ns']/old['median_wall_ns'],'cpu_ratio':a['median_cpu_ns']/old['median_cpu_ns'],'same_modes':a['selected']==old['selected']})
            if 'window-reference' not in modes:continue
            w=modes['window-reference'];e=modes['window-reference-a8'];strict=modes['segmented-reference']
            wr=w['median_wall_ns']/e['median_wall_ns'];cr=w['median_cpu_ns']/e['median_cpu_ns'];body=w['median_http_body_bytes']==e['median_http_body_bytes']
            raw=[r for r in c['trials'] if r['profile']==profile and r['forced_strategy']=='window-reference']
            older=[r for r in c['trials'] if r['profile']==profile and r['forced_strategy']=='window-reference-a8']
            match=all(not r['decision']['segments']['fallback_windows'] for r in raw+older)
            preflight=all(r['decision']['segments']['base_check_ns']==0 for r in raw)
            scan_skips=sum(r['decision']['existing_target_scan_skipped'] for r in raw)
            forced.append({'case':c['case'],'profile':profile,'window_a9_ms':w['median_wall_ns']/1e6,'window_a8_ms':e['median_wall_ns']/1e6,'window_a9_cpu_ms':w['median_cpu_ns']/1e6,'window_a8_cpu_ms':e['median_cpu_ns']/1e6,'wall_ratio':wr,'cpu_ratio':cr,'same_body':body,'zero_fallback':match,'no_preflight':preflight,'prior_scan_skips':scan_skips,'duplicate_hash_bytes_avoided':raw[0]['decision']['segments']['duplicate_patch_hash_bytes_avoided'],'strict_wall_ratio':w['median_wall_ns']/strict['median_wall_ns'],'strict_cpu_ratio':w['median_cpu_ns']/strict['median_cpu_ns'],'gate':'PASS' if body and match and preflight and wr<1 and cr<1 else 'FAIL'})
    return {'file':path.name,'mib':doc['size_mib'],'seed':doc['seed'],'rounds':doc['rounds'],'oracle_passes':sum(c['verified'] for c in doc['cases']),'warm_seeds':sum(len(c['warm_seed_downloads']) for c in doc['cases']),'auto_gates':sum(r['gate']=='PASS' for r in rows),'auto_total':len(rows),'forced_gates':sum(r['gate']=='PASS' for r in forced),'forced_total':len(forced),'auto':rows,'forced':forced,'auto_a8_control':auto_control}
def main():
    out=[summarize(D/f) for f in ('matched.json','holdout.json') if (D/f).exists()]
    (D/'scorecard.json').write_text(json.dumps(out,indent=2)+'\n')
    for d in out:
        print(d['file'],d['oracle_passes'],'exact;',d['auto_gates'],'/',d['auto_total'],'auto gates;',d['forced_gates'],'/',d['forced_total'],'forced matched gates')
        for r in d['auto']:print(r['gate'],r['case'],r['profile'],r['selected'],f"wall {r['wall_ratio']:.3f}x, body {r['body_ratio']:.3f}x, no-ref {r['auto_vs_no_ref_wall_ratio']:.3f}x")
        for r in d['forced']:print(r['gate'],r['case'],r['profile'],f"window-a9/a8 wall {r['wall_ratio']:.3f}x CPU {r['cpu_ratio']:.3f}x, same bytes {r['same_body']}, skipped installed scan {r['prior_scan_skips']}")
if __name__=='__main__':main()
