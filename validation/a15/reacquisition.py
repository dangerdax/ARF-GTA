"""Simulation-only, separately authorized lower-wire calibration probes.

The lab harness—not the twin—chooses which actual outcome is observed.
Recommendations are offline counterfactual evaluation, never executed.
"""
import csv,json,math,random,statistics
from pathlib import Path
from fusion_release.digital_twin import DigitalTwin,STAGES
from fusion_release.policy import Candidate
SIZE=8*1024**2
P=(80,40,350*1024**2,600*1024**2)
A=Candidate('whole',SIZE,1,SIZE,0,{},{});B=Candidate('fixed',SIZE//2,1,SIZE,0,{},{})
def timing(c,s):
    stages=dict.fromkeys(STAGES,0);stages['execution']=round(s*1e9);stages['planning']=20_000_000
    return dict(schema='arf-route-timing/1',observed=c.name,stages_ns=stages,total_ns=sum(stages.values()),learning_eligible=True)

def run():
    rows=[]
    for seed in range(98100,98200):
        rng=random.Random(seed);methods={'a14-passive':DigitalTwin(),'a15-lab-probe':DigitalTwin()}
        for _ in range(12):
            for c,sec in [(A,.8),(B,.10)]:
                s=sec*rng.uniform(.92,1.08)
                for t in methods.values():
                    d=t.plan([A,B],c,SIZE,P,'synthetic')
                    t.observe(d,c.name,timing(c,s),verified=True,auto_plan=c is A)
        probes=0;last_probe=-1000;last_baseline=None;need=False;blocked=False;since_shock=0
        for i in range(400):
            phase=0 if i<80 else 1 if i<160 else 2
            costs=((.8,.10),(.04,1.),(.8,.15))[phase]
            actual={c.name:cost*rng.uniform(.92,1.08) for c,cost in zip((A,B),costs)}
            seconds={k:v+.02 for k,v in actual.items()}
            for mode,t in [('static',None),('uncontrolled-stale',None),*methods.items()]:
                probe=False
                if mode=='static':route=A.name;reason='baseline';observed=A.name
                elif mode=='uncontrolled-stale':route=B.name;reason='stale';observed=B.name
                else:
                    authorized=A
                    if mode=='a15-lab-probe' and need and not blocked and since_shock>=3 and last_baseline is not None and B.wire<=A.wire and probes<(i+1)//32 and i-last_probe>=32:
                        authorized=B;probe=True;probes+=1;last_probe=i
                    d=t.plan([A,B],authorized,SIZE,P,'synthetic');assert d.authorized==authorized.name
                    route=authorized.name if probe else d.recommended;reason='lab-probe' if probe else d.reason;observed=authorized.name
                    before=t.shifts;t.observe(d,observed,timing(authorized,actual[observed]),verified=True,auto_plan=not probe)
                    if mode=='a15-lab-probe':
                        if probe:
                            if actual[observed]>2*last_baseline:blocked=True
                        else:
                            last_baseline=actual[observed]
                            if t.shifts>before:
                                blocked=False;need=True;since_shock=0
                            else:
                                since_shock+=1;need=B.name not in dict(d.forecasts)
                        assert probes<=(i+1)//32
                rows.append(dict(seed=seed,step=i,phase=phase,mode=mode,route=route,observed=observed,reason=reason,probe=probe,
                    seconds=seconds[route],baseline=seconds[A.name],regret=seconds[route]/min(seconds.values())-1,wire=SIZE if route==A.name else B.wire))
    out={'boundary':'Simulated matched counterfactual with separately authorized lab probes; no real network or production execution','seeds':100,'rows':len(rows),'metrics':{}}
    for mode in ('static','uncontrolled-stale','a14-passive','a15-lab-probe'):
        def metric(a):
            reg=sorted(r['regret'] for r in a);total=sum(r['seconds'] for r in a);base=sum(r['baseline'] for r in a)
            return dict(cases=len(a),recommendations=sum(r['route']!=A.name for r in a),actual_probes=sum(r['probe'] for r in a),
                harmful=sum(r['seconds']>1.1*r['baseline'] for r in a),p95_regret=reg[math.ceil(.95*len(reg))-1],median_regret=statistics.median(reg),
                total_seconds=total,wall_ratio=total/base,wire_fraction=sum(r['wire'] for r in a)/(len(a)*SIZE))
        a=[r for r in rows if r['mode']==mode]
        out['metrics'][mode]=dict(all=metric(a),phase={str(i):metric([r for r in a if r['phase']==i]) for i in range(3)})
    return out,rows

if __name__=='__main__':
    out,rows=run();root=Path(__file__).parent
    (root/'reacquisition.json').write_text(json.dumps(out,indent=2)+'\n')
    with (root/'reacquisition-raw.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print(json.dumps(out,indent=2))
