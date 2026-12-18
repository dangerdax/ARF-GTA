import random, math, statistics, json
from fusion_release.policy import Candidate,cost_at,guarded_selection
from fusion_release.route_intelligence import ShadowSelector,Observation

def run(seed,shift):
 r=random.Random(seed); s=ShadowSelector(); rows=[]; size=24*1048576
 for i in range(800):
  link=r.choice([20,80,500]); context=str(link); p=(link,40,350*1048576,600*1048576)
  options=[Candidate('whole',size,1,size,0,{},{}),Candidate('whole-zstd',size//2,1,size,0,{},{},size),Candidate('window-reference',size//20,3,size,0,{},{},size//20,size//2)]
  base=guarded_selection(options,size,p,p)
  if isinstance(base,tuple): base=base[0]
  pred={c.name:cost_at(c,size,p) for c in options}
  actual={n:v*math.exp(r.gauss(0,.08))*( (3 if shift and i>=400 else .8) if n=='window-reference' else 1) for n,v in pred.items()}
  d=s.evaluate(options,base,size,p,context); assert d['executed']==base.name
  if i>=200:
   best=min(actual.values()); rows.append((i,actual[base.name]/best-1,actual[d['recommended']]/best-1,d['recommended']!=base.name,actual[d['recommended']]>actual[base.name]*1.1))
  # Simulated paired observations, not live verified transfers.
  for n in pred:s.observe(Observation(n,context,pred[n],actual[n],True))
 return rows
if __name__=='__main__':
 out={}
 for shift in [False,True]:
  rows=sum((run(seed,shift) for seed in range(20)),[])
  out[str(shift)]={'cases':len(rows),'baseline_median_regret':statistics.median(x[1] for x in rows),'shadow_median_regret':statistics.median(x[2] for x in rows),'baseline_p95':sorted(x[1] for x in rows)[int(.95*len(rows))],'shadow_p95':sorted(x[2] for x in rows)[int(.95*len(rows))],'recommendations':sum(x[3] for x in rows),'harmful_over_10pct':sum(x[4] for x in rows),'execution_overrides':0}
 print(json.dumps(out,indent=2))
