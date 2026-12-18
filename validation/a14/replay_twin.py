"""A14 matched trace replay. Frozen family split; holdout feedback auto only."""
import argparse,json,math,statistics
from pathlib import Path
from fusion_release.policy import Candidate
from fusion_release.digital_twin import DigitalTwin
from fusion_release.component_recovery import ComponentRecoverySelector
DEV={'sparse-random-update','shifted-mixed-update','unrelated-compressible'}
TEST={'real-arf-zip','real-arf-tar'}
FORCED={'whole','whole-zstd','fixed','fixed-zstd','cdc','cdc-zstd','reference-zstd','segmented-reference','window-reference'}

def features(row):
    f=row.get('decision',{}).get('route_features')
    t=row.get('decision',{}).get('route_timing')
    if row['oracle']!='PASS' or not f or not t or t['learning_eligible'] is not True:return None
    assert f['authorized']==row['layout']==t['observed']
    assert f['artifact_bytes']==row['artifact_bytes']
    assert t['total_ns']==sum(t['stages_ns'].values())<=row['wall_ns']
    options=[Candidate(c['name'],c['wire'],c['requests'],c['raw_network'],0,{},{},c['compressed'],c['base_scan']) for c in f['candidates']]
    b=next(c for c in options if c.name==f['authorized'])
    return options,b,f['artifact_bytes'],tuple(f['params']),t

def summarize(rows):
    out={}
    for mode in sorted({r['mode'] for r in rows}):
        rr=[r for r in rows if r['mode']==mode];reg=sorted(r['regret'] for r in rr)
        out[mode]=dict(cases=len(rr),recommendations=sum(r['route']!=r['baseline'] for r in rr),
            beneficial_over_5pct=sum(r['seconds']<.95*r['baseline_seconds'] for r in rr),
            harm_over_10pct=sum(r['seconds']>1.1*r['baseline_seconds'] for r in rr),
            total_seconds=sum(r['seconds'] for r in rr),total_http_body_bytes=sum(r['wire'] for r in rr),
            p95_regret=reg[math.ceil(.95*len(reg))-1],median_regret=statistics.median(reg),
            actual_extra_body_bytes=sum(max(0,r['wire']-r['baseline_wire']) for r in rr))
    return out

def replay(doc):
    assert {c['case'] for c in doc['cases']}==DEV|TEST
    twin=DigitalTwin();prior=ComponentRecoverySelector(risk_slack=.05)
    calibrated=0;skipped=[];rows=[];stage_summary=[]
    # Controlled calibration: only the executed route of each matched dev trial,
    # and only the real auto rows teach the shared auto overhead.
    for case in doc['cases']:
        for profile in doc['profiles']:
            name=profile['name']
            values=[r for r in case['trials'] if r['profile']==name and r['forced_strategy']=='auto' and features(r)]
            if values:
                stage_summary.append(dict(case=case['case'],profile=name,auto_routes=[r['layout'] for r in values],
                    median_stage_ms={k:statistics.median(r['decision']['route_timing']['stages_ns'][k] for r in values)/1e6 for k in values[0]['decision']['route_timing']['stages_ns']},
                    median_total_ms=statistics.median(r['decision']['route_timing']['total_ns'] for r in values)/1e6))
        if case['case'] not in DEV:continue
        for r in case['trials']:
            if r['forced_strategy'] not in FORCED|{'auto'} or not features(r):continue
            options,b,size,p,t=features(r)
            d=twin.plan(options,b,size,p,r['profile'])
            assert twin.observe(d,b.name,t,verified=True,auto_plan=r['forced_strategy']=='auto')
            # Same controlled calibration for earlier comparator.
            d=prior.plan(options,b,size,p,r['profile'])
            prior.observe(d,b.name,r['wall_ns']/1e9,True)
            calibrated+=1
    for case in doc['cases']:
        if case['case'] not in TEST:continue
        for profile in doc['profiles']:
            name=profile['name']
            for i in range(doc['rounds']):
                group=[r for r in case['trials'] if r['profile']==name and r['trial']==i and features(r)]
                a=next((r for r in group if r['forced_strategy']=='auto'),None)
                if not a:skipped.append((case['case'],name,i));continue
                options,b,size,p,t=features(a)
                obs={r['layout']:r for r in group if r['forced_strategy'] in FORCED and r['layout']==r['forced_strategy']}
                obs[b.name]=a
                options=[c for c in options if c.name in obs]
                d=twin.plan(options,b,size,p,name)
                pd=prior.plan(options,b,size,p,name)
                assert d.authorized==pd.authorized==b.name
                # Access alternative outcomes only AFTER both decisions.
                optimum=min(obs[c.name]['wall_ns'] for c in options)/1e9
                for mode,route,reason in [('static',b.name,'baseline'),('a13-risk',pd.recommended,pd.reason),('a14-twin',d.recommended,d.reason)]:
                    observed=obs[route];seconds=observed['wall_ns']/1e9
                    rows.append(dict(case=case['case'],profile=name,trial=i,mode=mode,route=route,baseline=b.name,reason=reason,seconds=seconds,
                        baseline_seconds=a['wall_ns']/1e9,regret=seconds/optimum-1,wire=observed['http_body_bytes'],baseline_wire=a['http_body_bytes'],
                        forecasts=d.forecasts if mode=='a14-twin' else []))
                # Shadow only: actual baseline observed, never recommended arm.
                twin.observe(d,b.name,t,verified=True,auto_plan=True)
                prior.observe(pd,b.name,a['wall_ns']/1e9,True)
    return dict(boundary='Matched measured forced counterfactual; not actual adaptive execution. Real ZIP/TAR formats share a release pair; not independent families. Whole body and wall measurements include forced overhead.',calibration_rows=calibrated,
        exact=sum(c['verified'] for c in doc['cases']),warm_seeds=sum(len(c['warm_seed_downloads']) for c in doc['cases']),
        twin_entries=twin.entries,twin_drift_resets=twin.shifts,metrics=summarize(rows),stage_summary=stage_summary,skipped=skipped,rows=rows)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.input.is_dir():
        doc=json.loads((a.input/'metadata.json').read_text())
        doc['cases']=[json.loads((a.input/name).read_text()) for name in doc.pop('case_files')]
    else:doc=json.loads(a.input.read_text())
    out=replay(doc);a.output.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({k:v for k,v in out.items() if k!='rows'},indent=2))
