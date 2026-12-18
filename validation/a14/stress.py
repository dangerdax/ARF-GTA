"""Controlled digital twin reversal stress; offline simulator, no network."""
import json,random,statistics
from pathlib import Path
from fusion_release.digital_twin import DigitalTwin,STAGES
from fusion_release.policy import Candidate
SIZE=8*1024**2
PARAMS=(80,40,350*1024**2,600*1024**2)
A=Candidate('whole',SIZE,1,SIZE,0,{},{});B=Candidate('fixed',SIZE//2,1,SIZE,0,{},{})
def trace(route,sec):
    stages=dict.fromkeys(STAGES,0);stages['execution']=round(sec*1e9);stages['planning']=20_000_000
    return dict(schema='arf-route-timing/1',observed=route.name,learning_eligible=True,stages_ns=stages,total_ns=sum(stages.values()))
def run():
    rows=[];shifts=[]
    for seed in range(97000,97100):
        rng=random.Random(seed);t=DigitalTwin()
        for _ in range(12):
            for route,cost in ((A,.8),(B,.10)):
                d=t.plan([A,B],route,SIZE,PARAMS,'synthetic')
                t.observe(d,route.name,trace(route,cost*rng.uniform(.92,1.08)),verified=True,auto_plan=route is A)
        for i in range(120):
            phase=i//40;costs=((.8,.10),(.04,1.),(.8,.15))[phase]
            actual={c.name:x*rng.uniform(.92,1.08) for c,x in zip((A,B),costs)}
            d=t.plan([A,B],A,SIZE,PARAMS,'synthetic')
            assert d.authorized==A.name
            route=d.recommended;dt=actual[route]+.02;base=actual[A.name]+.02
            rows.append(dict(seed=seed,tick=i,phase=phase,route=route,reason=d.reason,seconds=dt,baseline=base,
                harm=dt>base*1.1,wire=SIZE if route==A.name else SIZE//2))
            t.observe(d,A.name,trace(A,actual[A.name]),verified=True,auto_plan=True)
        shifts.append(t.shifts)
    result={'boundary':'synthetic stress, deterministic design, forced initial calibration; shadow baseline feedback only','cases':len(rows),'seeds':100,
            'drift_resets':sum(shifts),'per_phase':{}}
    for i in range(3):
        a=[r for r in rows if r['phase']==i]
        result['per_phase'][str(i)]=dict(cases=len(a),recommendations=sum(r['route']!=A.name for r in a),harmful=sum(r['harm'] for r in a),
            total_seconds=sum(r['seconds'] for r in a),baseline_seconds=sum(r['baseline'] for r in a),wire_fraction=sum(r['wire'] for r in a)/(len(a)*SIZE))
    result['raw_rows']=rows
    return result
if __name__=='__main__':
    r=run();Path(__file__).with_name('stress.json').write_text(json.dumps({k:v for k,v in r.items() if k!='raw_rows'},indent=2)+'\n')
    import csv
    with Path(__file__).with_name('stress-raw.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(r['raw_rows'][0]));w.writeheader();w.writerows(r['raw_rows'])
    print(json.dumps({k:v for k,v in r.items() if k!='raw_rows'}))
