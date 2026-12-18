"""Offline feasibility bound; oracle labels never supplied to learner.

For P95 regret <=10%, at least ceil(95% of N) cases must choose a
route with <=1.1x minimum time. Among these, minimize positive wire
difference vs baseline. Choose least extra wire within threshold for
each case, then discard up to floor(5% of N) largest extra costs.
This is a lower bound ignoring chronological, probing and per-job
constraints (not an implementable online policy).
"""
import importlib.util,json,math
from pathlib import Path
spec=importlib.util.spec_from_file_location('a12_sim',Path(__file__).parents[1]/'a12'/'simulate.py')
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
def floor(start,seeds,steps=800):
    out={}
    for sc in base.SCENARIOS:
        costs=[];raw=0
        for seed in range(start,start+seeds):
            for i,ctx,p,size,options,b,nom,actual in base.generate(seed,sc,steps):
                if i<steps//4:continue
                fastest=min(actual.values())
                costs.append(min(max(0,c.wire-b.wire) for c in options if actual[c.name]<=1.10*fastest))
                raw+=size
        drops=len(costs)-math.ceil(.95*len(costs))
        unavoidable=sum(sorted(costs)[:len(costs)-drops])
        out[sc]=dict(cases=len(costs),permitted_bad=drops,raw_bytes=raw,minimum_extra_wire_bytes=unavoidable,minimum_extra_raw_fraction=unavoidable/raw)
    return out
if __name__=='__main__':
    out=floor(83100,20)
    d=json.loads((Path(__file__).parent/'holdout'/'summary.json').read_text())['scenarios']
    for sc,m in out.items():
        m['a12_extra_raw_fraction']=d[sc]['a12']['extra_raw_fraction']
        m['a13_extra_raw_fraction']=d[sc]['a13-component']['extra_raw_fraction']
        m['a12_wire_gate_feasible_in_oracle']=m['minimum_extra_raw_fraction']<=m['a12_extra_raw_fraction']
    (Path(__file__).parent/'traffic-floor.json').write_text(json.dumps(out,indent=2)+'\n')
    for sc,m in out.items():print(sc,f"oracle floor {m['minimum_extra_raw_fraction']:.3%}; a12 {m['a12_extra_raw_fraction']:.3%}; a13 {m['a13_extra_raw_fraction']:.3%}; feasible {m['a12_wire_gate_feasible_in_oracle']}")
