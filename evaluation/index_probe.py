import os,sys,tempfile,time,random,statistics,json,gzip
from pathlib import Path
sys.path.insert(0,os.getcwd())
from evaluation.benchmark import fixtures
from evaluation.oracle import expected,verify
from relayfabric.core import Store
from relayfabric.service import DataPlane
for workload in ('telemetry','compressible','high_alert','full_retrieval','small_records'):
 with tempfile.TemporaryDirectory() as tmp:
  s0=Store(Path(tmp)/'base.db'); s1=Store(Path(tmp)/'index.db')
  s1.db.execute('CREATE INDEX events_scope_id_experiment ON events(scope,id)')
  s1.db.commit()
  token='temporary-profile-token-2026'
  a0=DataPlane(s0,token,'cell-');a1=DataPlane(s1,token,'cell-')
  def req(scope,op,**extra):return dict(scope=scope,op=op,version='arf/1',token=token,**extra)
  groups=list(fixtures(4096,workload,2026))
  Q=[(req(scope,'query',mode='auto',ids=ids),expected(rows,scope,ids)) for scope,rows,ids in groups]
  rng=random.Random(821); ingest=[0,0]
  for scope,rows,ids in groups:
   order=[0,1];rng.shuffle(order)
   for i in order:
    a=[a0,a1][i]
    st=time.process_time_ns();res=a.process(req(scope,'ingest',events=rows));ingest[i]+=time.process_time_ns()-st
    assert json.loads(gzip.decompress(res))['ok']
  for name,s in [('unmodified',s0),('indexed',s1)]:
   print(workload,name,s.db.execute('EXPLAIN QUERY PLAN SELECT hash,raw FROM events WHERE scope=? ORDER BY id',(groups[0][0],)).fetchall(),flush=True) if workload=='telemetry' else None
  samples=[[],[]];checks=0
  for repeat in range(3):
   order=[0,1];rng.shuffle(order)
   for i in order:
    elapsed=0; a=[a0,a1][i]
    for q,t in Q:
     st=time.process_time_ns();res=a.process(q);elapsed+=time.process_time_ns()-st
     verify(json.loads(gzip.decompress(res)),t);checks+=1
    samples[i].append(elapsed/len(Q)/1e6)
  median=[statistics.median(s) for s in samples]
  print(workload,'baseline',round(median[0],3),'indexed',round(median[1],3),'reduction_pct',round(100*(1-median[1]/median[0]),1),'ingest total ms base/index',*[round(n/1e6,2) for n in ingest],'checked',checks,flush=True)
  s0.close();s1.close()
