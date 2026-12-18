"""Compact measured scorecard and original trace split (lossless JSON values)."""
import argparse,json,hashlib
from pathlib import Path
def summarize(path):
 d=json.loads(path.read_text())
 rows=[]
 for c in d['cases']:
    for profile,m in c['summary'].items():
        best,conv=min(((k,v) for k,v in m.items() if k in ('whole','whole-zstd','fixed','fixed-zstd','cdc','cdc-zstd')),key=lambda x:x[1]['median_wall_ns'])
        a=m['auto']
        rows.append(dict(case=c['case'],profile=profile,selected=a['selected'],fastest_conventional=best,
                         auto_wall_ms=a['median_wall_ns']/1e6,conventional_wall_ms=conv['median_wall_ns']/1e6,
                         auto_http_body_bytes=a['median_http_body_bytes'],conventional_http_body_bytes=conv['median_http_body_bytes'],
                         wall_ratio=a['median_wall_ns']/conv['median_wall_ns'],
                         body_ratio=a['median_http_body_bytes']/conv['median_http_body_bytes'],
                         auto_vs_no_reference=a['median_wall_ns']/m['auto-no-reference']['median_wall_ns']))
 return dict(file=path.name,exact=sum(c['verified'] for c in d['cases']),warm_seeds=sum(len(c['warm_seed_downloads']) for c in d['cases']),rows=rows)
if __name__=='__main__':
 root=Path(__file__).parent
 docs=[summarize(root/name) for name in ['real-release-pairs.json','measured-trace.json']]
 (root/'measured-scorecard.json').write_text(json.dumps(docs,indent=2)+'\n')
 d=json.loads((root/'measured-trace.json').read_text())
 cases=d.pop('cases');parts=root/'trace-data';parts.mkdir(exist_ok=True)
 d['case_files']=[]
 for c in cases:
    filename=c['case']+'.json';d['case_files'].append(filename)
    (parts/filename).write_text(json.dumps(c,indent=2)+'\n')
 (parts/'metadata.json').write_text(json.dumps(d,indent=2)+'\n')
 # Verify split preserves all JSON values.
 m=json.loads((parts/'metadata.json').read_text());m['cases']=[json.loads((parts/k).read_text()) for k in m.pop('case_files')]
 assert m==json.loads((root/'measured-trace.json').read_text())
 for doc in docs:
    print(doc['file'],doc['exact'],'exact',doc['warm_seeds'],'warm seeds')
    for r in doc['rows']:print(r['case'],r['profile'],f"wall {r['wall_ratio']:.3f}x wire {r['body_ratio']:.3f}x")
