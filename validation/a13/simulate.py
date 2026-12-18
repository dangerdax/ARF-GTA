"""Matched a12 controls and a13 partial-feedback candidates; oracle eval only."""
import argparse,csv,importlib.util,json,math,statistics
from pathlib import Path
from fusion_release.component_recovery import ComponentRecoverySelector
from fusion_release.recovery_intelligence import RecoverySelector
spec=importlib.util.spec_from_file_location('a12_sim',Path(__file__).parents[1]/'a12'/'simulate.py')
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
def run(seed,scenario,n,variants):
    methods={'a12':RecoverySelector()}
    for v in variants:methods[v]=ComponentRecoverySelector(scalar_only=v=='a13-scalar',risk_slack=.05 if v=='a13-risk' else None)
    for i,ctx,p,size,options,authorized,nominal,actual in base.generate(seed,scenario,n):
        # Oracle hidden in this driver; selectors see only their own outcome.
        for mode,s in methods.items():
            d=s.plan(options,authorized,size,p,ctx);assert d.authorized==authorized.name
            route=d.recommended
            c=next(c for c in options if c.name==route)
            if i>=n//4:
                yield dict(seed=seed,scenario=scenario,step=i,mode=mode,route=route,
                    baseline=authorized.name,reason=d.reason,regret=actual[route]/min(actual.values())-1,
                    seconds=actual[route],baseline_seconds=actual[authorized.name],wire=c.wire,
                    raw=size,extra=max(0,c.wire-authorized.wire))
            s.observe(d,route,actual[route],True)
            assert s.extra_bytes<=int(s.extra_fraction*s.raw_bytes)
            if mode!='a12':assert s.probes<=s.tick//s.probe_every
def summary(rows,modes):
    out={}
    def metrics(a):
        regrets=sorted(r['regret'] for r in a)
        return dict(cases=len(a),median_regret=statistics.median(regrets),
            p95_regret=regrets[math.ceil(.95*len(a))-1],total_seconds=sum(r['seconds'] for r in a),
            total_wire=sum(r['wire'] for r in a),extra_raw_fraction=sum(r['extra'] for r in a)/sum(r['raw'] for r in a),
            recommendations=sum(r['route']!=r['baseline'] for r in a),probes=sum('probe' in r['reason'] for r in a),
            harmful_over_10pct=sum(r['seconds']>1.1*r['baseline_seconds'] for r in a))
    for sc in base.SCENARIOS:
        out[sc]={mode:metrics([r for r in rows if r['scenario']==sc and r['mode']==mode]) for mode in modes}
    return out
def main():
    p=argparse.ArgumentParser();p.add_argument('--start',type=int,required=True);p.add_argument('--seeds',type=int,required=True)
    p.add_argument('--steps',type=int,default=800);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--variants',nargs='+',choices=['a13-scalar','a13-component','a13-risk'],default=['a13-scalar','a13-component']);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    rows=[r for scenario in base.SCENARIOS for seed in range(a.start,a.start+a.seeds) for r in run(seed,scenario,a.steps,a.variants)]
    out=summary(rows,['a12']+a.variants)
    with (a.output/'raw.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    (a.output/'summary.json').write_text(json.dumps(dict(seed_start=a.start,seeds=a.seeds,steps=a.steps,scenarios=out,authority_invariant='PASS'),indent=2)+'\n')
    for sc,modes in out.items():
        print(sc,' | '.join(f"{m}: p95={v['p95_regret']:.1%} harm={v['harmful_over_10pct']} extra/raw={v['extra_raw_fraction']:.1%}" for m,v in modes.items()))
if __name__=='__main__':main()
