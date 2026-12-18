"""Seeded, online partial-feedback digital twin. No real transfers or live overrides."""
import argparse
import csv
import json
import math
import random
import statistics
from pathlib import Path
from fusion_release.policy import Candidate, cost_at, select
from fusion_release.route_intelligence import Observation,ShadowSelector
from fusion_release.recovery_intelligence import RecoverySelector

SCENARIOS=('stable','reference-shift','cpu-shift','network-shift','mixed-cache','transient')
MODES=('static','a11','a12')
def generate(seed,scenario,n):
    r=random.Random(seed)
    for i in range(n):
        link=r.choice([20,80,500])
        size=r.choice([8,24,64])*1048576
        rtt=r.choice([10,40,80])
        # Context includes known link and RTT class, not hidden conditions.
        ctx=f'{link}:{rtt}'
        p=(link,rtt,350*1048576,600*1048576)
        comp=r.choice([.4,.5,.7])
        ref=r.choice([.025,.05,.12])
        options=[Candidate('whole',size,1,size,0,{},{}),
                 Candidate('whole-zstd',int(size*comp),1,size,0,{},{},size)]
        if not (scenario=='mixed-cache' and i>=n//2 and r.random()<.35):
            options.append(Candidate('window-reference',int(size*ref),3,size,0,{},{},int(size*ref),size//2))
        costs={c.name:cost_at(c,size,p) for c in options}
        baseline=select(options,lambda c:costs[c.name])
        changed=i>=n//2
        # Costs are distinct from cost model: hidden rate, CPU and route penalties.
        actual={}
        for c in options:
            rate=link*(.25 if scenario=='network-shift' and changed else 1)
            cpu=(.25 if scenario=='cpu-shift' and changed else 1)
            v=cost_at(c,size,(rate,rtt,p[2]*cpu,p[3]*cpu))
            if c.name=='window-reference':
                v*=.8
                if scenario=='reference-shift' and changed:v*=3.75
                if scenario=='mixed-cache' and changed:v*=2
                if scenario=='transient' and n//2<=i<3*n//4:v*=3.75
            actual[c.name]=v*math.exp(r.gauss(0,.08))
        yield i,ctx,p,size,options,baseline,costs,actual

def run(seed,scenario,n=800):
    a11=ShadowSelector(); a12=RecoverySelector()
    rows=[]
    for i,ctx,p,size,options,base,nominal,actual in generate(seed,scenario,n):
        a=a11.evaluate(options,base,size,p,ctx)
        d=a12.plan(options,base,size,p,ctx)
        assert a['executed']==d.authorized==base.name
        choices={'static':base.name,'a11':a['recommended'],'a12':d.recommended}
        for mode,route in choices.items():
            best=min(actual.values())
            if i>=n//4:
                rows.append(dict(seed=seed,scenario=scenario,step=i,mode=mode,route=route,
                    baseline=base.name,reason=d.reason if mode=='a12' else 'baseline',
                    regret=actual[route]/best-1,seconds=actual[route],baseline_seconds=actual[base.name],
                    wire=next(c.wire for c in options if c.name==route),raw=size,
                    extra=max(0,next(c.wire for c in options if c.name==route)-base.wire)))
        # Counterfactual oracle above is evaluation-only. Each learner gets exactly
        # its own simulated executed route, never alternative costs or future data.
        route=choices['a11'];a11.observe(Observation(route,ctx,nominal[route],actual[route],True))
        route=choices['a12'];a12.observe(d,route,actual[route],True)
        assert a12.extra_bytes<=int(a12.extra_fraction*a12.raw_bytes)
    return rows

def summarize(rows):
    ret={}
    for scenario in SCENARIOS:
        ret[scenario]={}
        for mode in MODES:
            a=[r for r in rows if r['scenario']==scenario and r['mode']==mode]
            regrets=sorted(r['regret'] for r in a)
            ret[scenario][mode]=dict(cases=len(a),median_regret=statistics.median(regrets),
                p95_regret=regrets[math.ceil(.95*len(a))-1],
                total_seconds=sum(r['seconds'] for r in a),
                wire_bytes=sum(r['wire'] for r in a),raw_bytes=sum(r['raw'] for r in a),
                extra_wire_bytes=sum(r['extra'] for r in a),
                recommendations=sum(r['route']!=r['baseline'] for r in a),
                probes=sum(r['reason']=='probe' for r in a),
                harmful_over_10pct=sum(r['seconds']>1.1*r['baseline_seconds'] for r in a))
    return ret

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--start',type=int,default=71000);ap.add_argument('--seeds',type=int,default=20);ap.add_argument('--steps',type=int,default=800);ap.add_argument('--output',type=Path,required=True);args=ap.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    rows=[row for scenario in SCENARIOS for seed in range(args.start,args.start+args.seeds) for row in run(seed,scenario,args.steps)]
    with (args.output/'raw.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    out=summarize(rows)
    (args.output/'summary.json').write_text(json.dumps(dict(seed_start=args.start,seeds=args.seeds,steps=args.steps,scenarios=out,authority_invariant='PASS'),indent=2)+'\n')
    for scenario,modes in out.items():
        print(scenario, ' '.join(f"{m}: p95={v['p95_regret']:.1%}, extra/raw={v['extra_wire_bytes']/v['raw_bytes']:.1%}, harmful={v['harmful_over_10pct']}, recommendations={v['recommendations']}" for m,v in modes.items()))
