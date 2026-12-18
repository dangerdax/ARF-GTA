"""Reproduce release/5 gates on primary and holdout without changing thresholds."""
import json
from pathlib import Path

D=Path(__file__).parent
def read(path):
    doc=json.loads(path.read_text());rows=[];alg=[]
    for case in doc['cases']:
        for profile,modes in case['summary'].items():
            a=modes['auto'];b=modes['auto-no-reference']
            key,conv=min(((m,r) for m,r in modes.items() if not m.startswith('auto') and m not in ('segmented-reference','window-reference')),key=lambda pair:pair[1]['median_wall_ns'])
            wall=a['median_wall_ns']/conv['median_wall_ns']
            wire=a['median_http_body_bytes']/conv['median_http_body_bytes']
            nonref=a['median_wall_ns']/b['median_wall_ns']
            favorable=case['case'] in ('sparse-random-update','shifted-mixed-update')
            paced=profile.startswith('paced')
            gate=wall<=.8 and wire<=.2 if favorable and paced else nonref<=1.1
            if not favorable:gate=gate and case['publication']['segment_status']!='retained'
            rows.append({'case':case['case'],'profile':profile,'selected':a['selected'],'fastest_conventional':key,'auto_ms':a['median_wall_ns']/1e6,'conventional_ms':conv['median_wall_ns']/1e6,'auto_http_body_bytes':a['median_http_body_bytes'],'conventional_http_body_bytes':conv['median_http_body_bytes'],'wall_ratio_vs_fastest_conventional':wall,'body_ratio_vs_fastest_conventional':wire,'wall_ratio_vs_no_reference_auto':nonref,'gate':'PASS' if gate else 'FAIL'})
            if 'window-reference' in modes:
                w=modes['window-reference'];e=modes['segmented-reference']
                win=[r for r in case['trials'] if r['profile']==profile and r['forced_strategy']=='window-reference']
                body=w['median_http_body_bytes']==e['median_http_body_bytes']
                w_cpu=w['median_cpu_ns']/e['median_cpu_ns'];w_wall=w['median_wall_ns']/e['median_wall_ns']
                zero=all(r['decision']['segments']['base_check_ns']==0 for r in win)
                alg.append({'case':case['case'],'profile':profile,'wall_ratio':w_wall,'cpu_ratio':w_cpu,'same_body_bytes':body,'no_preflight':zero,'window_wall_ms':w['median_wall_ns']/1e6,'exact_wall_ms':e['median_wall_ns']/1e6,'window_cpu_ms':w['median_cpu_ns']/1e6,'exact_cpu_ms':e['median_cpu_ns']/1e6,'window_rss_kib':w['median_peak_rss_kib'],'exact_rss_kib':e['median_peak_rss_kib'],'gate':'PASS' if body and zero and w_cpu<1 and w_wall<1 else 'FAIL'})
    return {'file':path.name,'seed':doc['seed'],'mib':doc['size_mib'],'rounds':doc['rounds'],'oracle_passes':sum(c['verified'] for c in doc['cases']),'warm_seed_passes':sum(len(c['warm_seed_downloads']) for c in doc['cases']),'gates_passed':sum(r['gate']=='PASS' for r in rows),'gates_total':len(rows),'algorithm_gates_passed':sum(r['gate']=='PASS' for r in alg),'algorithm_gates_total':len(alg),'rows':rows,'matched_reference':alg}

def main():
    out=[read(D/f) for f in ('matched.json','holdout.json') if (D/f).exists()]
    (D/'scorecard.json').write_text(json.dumps(out,indent=2)+'\n')
    for result in out:
        print(result['file'],result['oracle_passes'],'exact outcomes; auto',result['gates_passed'],'/',result['gates_total'],'; forced improvement',result['algorithm_gates_passed'],'/',result['algorithm_gates_total'])
        for r in result['rows']:print(r['gate'],r['case'],r['profile'],r['selected'],f"wall {r['wall_ratio_vs_fastest_conventional']:.3f}x, bytes {r['body_ratio_vs_fastest_conventional']:.3f}x, auto/no-ref {r['wall_ratio_vs_no_reference_auto']:.3f}x")
        for r in result['matched_reference']:print(r['gate'],r['case'],r['profile'],f"window/exact wall {r['wall_ratio']:.3f}x, CPU {r['cpu_ratio']:.3f}x, same bytes {r['same_body_bytes']}, no preflight {r['no_preflight']}, RSS {r['window_rss_kib']}/{r['exact_rss_kib']} KiB")
if __name__=='__main__':main()
