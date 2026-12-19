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
from q5 import ingest_csv
from pathlib import Path
import tempfile
valid='epoch,index,value\n'+''.join(f'0,{i},{i}\n' for i in range(128))+'1,0,4294967295\n1,0,17\n'
with tempfile.TemporaryDirectory() as td:
 p=Path(td)/'x.csv';p.write_text(valid)
 d=ingest_csv(p,task='fingerprint');z=execute(d,'q5_auto',True);assert z['verified_scalar'] and z['stats']['compact_leaf_cache']==1
 assert z['snapshots'][-1]['queries'][0]['sum']==sum(range(128))+17
 for bad in ['epoch,index,value,value\n0,0,1,2\n','epoch,index,value\n0,1,2\n',valid+'3,0,2\n',valid+'1,128,1\n',valid+'1,0,-1\n',valid+'1,0,4294967296\n',valid+'1,0,1,2\n',valid+'0,0,1\n',valid+'1,0,1e2\n']:
  p.write_text(bad)
  try:ingest_csv(p);raise AssertionError('invalid CSV accepted')
  except ValueError:pass
 print('2 exact CSV snapshots, 9 malformed CSV variants rejected, compact leaf cache verified')
d=ingest_csv(Path(__file__).parent/'host_trace.csv');assert execute(d,'q5_auto',True)['verified_scalar'];print('13 captured host snapshots scalar-verified')
