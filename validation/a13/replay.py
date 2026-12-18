"""Offline counterfactual replay of measured signed HTTPS matched trials."""
import argparse,csv,json,math,statistics
from pathlib import Path
from fusion_release.policy import Candidate
from fusion_release.recovery_intelligence import RecoverySelector
from fusion_release.component_recovery import ComponentRecoverySelector
FORCED={'whole','whole-zstd','fixed','fixed-zstd','cdc','cdc-zstd','reference-zstd','segmented-reference','window-reference'}

def load_trace(path):
    if path.is_dir():
        doc=json.loads((path/'metadata.json').read_text())
        doc['cases']=[json.loads((path/k).read_text()) for k in doc.pop('case_files')]
        return doc
    return json.loads(path.read_text())

def replay(doc):
    policies={'a12':RecoverySelector(),'a13-component':ComponentRecoverySelector(),
              'a13-risk':ComponentRecoverySelector(risk_slack=.05)}
    rows=[];skipped=[]
    for case in doc['cases']:
        for profile in doc['profiles']:
            name=profile['name']
            for i in range(doc['rounds']):
                trials=[r for r in case['trials'] if r['trial']==i and r['profile']==name and r['oracle']=='PASS']
                auto=next((r for r in trials if r['forced_strategy']=='auto'),None)
                if not auto or not auto.get('decision',{}).get('route_features'):
                    skipped.append((case['case'],name,i,'missing auto trace'));continue
                f=auto['decision']['route_features'];assert f['schema']=='arf-route-features/1'
                assert f['authorized']==auto['layout'] and f['artifact_bytes']==auto['artifact_bytes']
                observations={r['layout']:r for r in trials if r['forced_strategy'] in FORCED and r['forced_strategy']==r['layout']}
                observations[auto['layout']]=auto
                options=[Candidate(c['name'],c['wire'],c['requests'],c['raw_network'],0,{},{},c['compressed'],c['base_scan']) for c in f['candidates'] if c['name'] in observations]
                baseline=next((c for c in options if c.name==auto['layout']),None)
                if baseline is None:
                    skipped.append((case['case'],name,i,'missing baseline'));continue
                size=f['artifact_bytes'];params=tuple(f['params']);ctx=name
                for mode,s in [('static',None),*policies.items()]:
                    if s:
                        d=s.plan(options,baseline,size,params,ctx);assert d.authorized==baseline.name
                        route=d.recommended;reason=d.reason
                    else:route=baseline.name;reason='baseline'
                    # Counterfactual forced timings only accessed after recommendation.
                    measured=observations[route]
                    seconds=measured['wall_ns']/1e9
                    optimum=min(observations[c.name]['wall_ns'] for c in options)/1e9
                    rows.append(dict(case=case['case'],profile=name,trial=i,mode=mode,route=route,
                        baseline=baseline.name,reason=reason,seconds=seconds,regret=seconds/optimum-1,
                        baseline_seconds=auto['wall_ns']/1e9,wire=measured['http_body_bytes'],baseline_wire=auto['http_body_bytes'],candidates=len(options)))
                    if s:s.observe(d,route,seconds,True)
    metrics={}
    for mode in ['static',*policies]:
        x=[r for r in rows if r['mode']==mode];reg=sorted(r['regret'] for r in x)
        metrics[mode]=dict(cases=len(x),p95_regret=reg[math.ceil(.95*len(x))-1],median_regret=statistics.median(reg),
                    total_seconds=sum(r['seconds'] for r in x),total_http_body_bytes=sum(r['wire'] for r in x),
                    recommendations=sum(r['route']!=r['baseline'] for r in x),
                    harmful_over_10pct=sum(r['seconds']>1.1*r['baseline_seconds'] for r in x))
    return {'boundary':'MEASURED_TRACE_REPLAY matched forced timings, not executed adaptive routes; repeated small release pairs; different planning overhead','metrics':metrics,'skipped':skipped,'rows':rows}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=replay(load_trace(a.input));a.output.write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps(out['metrics'],indent=2));print('Skipped',out['skipped'])
