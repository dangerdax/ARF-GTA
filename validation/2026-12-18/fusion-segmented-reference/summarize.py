"""Reproduce the preregistered gates directly from archived trial medians."""
import json
from pathlib import Path
D=Path(__file__).parent
def read(path):
    doc=json.loads(path.read_text());rows=[]
    for c in doc['cases']:
        for profile,modes in c['summary'].items():
            a=modes['auto'];b=modes['auto-no-reference']
            key,conv=min(((m,r) for m,r in modes.items() if not m.startswith('auto') and m!='segmented-reference'),key=lambda pair:pair[1]['median_wall_ns'])
            wall=a['median_wall_ns']/conv['median_wall_ns']
            wire=a['median_http_body_bytes']/conv['median_http_body_bytes']
            nonref=a['median_wall_ns']/b['median_wall_ns']
            favorable=c['case'] in ('sparse-random-update','shifted-mixed-update')
            paced=profile.startswith('paced')
            gate=wall<=.8 and wire<=.2 if favorable and paced else nonref<=1.1
            if not favorable:gate=gate and c['publication']['segment_status']!='retained'
            rows.append({'case':c['case'],'profile':profile,'selected':a['selected'],'fastest_conventional':key,
                         'auto_ms':a['median_wall_ns']/1e6,'conventional_ms':conv['median_wall_ns']/1e6,
                         'auto_http_body_bytes':a['median_http_body_bytes'],'conventional_http_body_bytes':conv['median_http_body_bytes'],
                         'wall_ratio_vs_fastest_conventional':wall,'body_ratio_vs_fastest_conventional':wire,
                         'wall_ratio_vs_no_reference_auto':nonref,'gate':'PASS' if gate else 'FAIL'})
    return {'file':path.name,'seed':doc['seed'],'mib':doc['size_mib'],'rounds':doc['rounds'],
            'oracle_passes':sum(c['verified'] for c in doc['cases']),
            'warm_seed_passes':sum(len(c['warm_seed_downloads']) for c in doc['cases']),
            'gates_passed':sum(r['gate']=='PASS' for r in rows),'gates_total':len(rows),'rows':rows}

def main():
    out=[read(D/f) for f in ('matched.json','holdout.json','tuned-24mib.json') if (D/f).exists()]
    (D/'scorecard.json').write_text(json.dumps(out,indent=2)+'\n')
    for result in out:
        print(result['file'],result['oracle_passes'],'exact outcomes',result['gates_passed'],'/',result['gates_total'],'gates')
        for r in result['rows']:
            print(r['gate'],r['case'],r['profile'],r['selected'][0],
                  f"wall {r['wall_ratio_vs_fastest_conventional']:.3f}x, bytes {r['body_ratio_vs_fastest_conventional']:.3f}x, auto/no-ref {r['wall_ratio_vs_no_reference_auto']:.3f}x")
if __name__=='__main__':main()
