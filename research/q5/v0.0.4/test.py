import random,json
from q5 import execute,METHODS
r=random.Random(81729);checks=0
for n in (128,256,1024):
 for op in ('telemetry','fingerprint'):
  values=[r.randrange(2**32) for _ in range(n)]
  batches=[[],[[0,0],[0,2**32-1]],[[n-1,0]],[[i,r.randrange(2**32)] for i in range(n)],[[i,0] for i in range(n)]]
  data=dict(values=values,task=op,threshold=2**31,nodes=list(range(1,2*(n//128))),updates=batches)
  for m in METHODS:
   out=execute(data,m,True);assert out['verified_scalar'];checks+=len(out['snapshots'])
   if op=='telemetry':assert not out['stats']['memo_on']
# No-repeat -> repeat -> random regime: explicit check activation, reuse, deactivation.
n=4096;raw=[1,2,3,4]*1024
epochs=[]
for e in range(8):
 vals=[r.randrange(2**32) for _ in range(n)]
 if e>=4:vals=[11+e,22+e,33+e,44+e]*1024
 epochs.append([[i,v] for i,v in enumerate(vals)])
d=execute(dict(values=raw,task='fingerprint',nodes=[1,2,3],updates=epochs),'q5_auto',True);checks+=len(d['snapshots'])
assert d['stats']['memo_activations']>=2 and d['stats']['memo_deactivations']>=1 and d['stats']['memo_hits']>0,d['stats']
bad=[{'values':[0]*127},{'values':[0]*128,'nodes':[2]},{'values':[0]*128,'updates':[[[128,1]]]},{'values':[-1]*128},{'values':[0]*128,'updates':[[[0,2**32]]]},{'values':[True]*128},{'values':[0]*128,'threshold':-1}]
for data in bad:
 try:execute(data,'q5_auto');raise AssertionError('bad accepted')
 except ValueError:pass
print(f'{checks} exact scalar-verified snapshots; {len(bad)} invalid inputs rejected; memo activated {d["stats"]["memo_activations"]} times, deactivated {d["stats"]["memo_deactivations"]} times, {d["stats"]["memo_hits"]} exact hits')
