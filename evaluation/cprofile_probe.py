import os,sys,tempfile,cProfile,pstats,time,statistics
from pathlib import Path
sys.path.insert(0,os.getcwd())
from evaluation.benchmark import fixtures
from evaluation.direct_source import DirectSource
from evaluation.wire import response
from evaluation.oracle import expected,verify
from relayfabric.core import Store
from relayfabric.service import DataPlane
import gzip,json
from collections import defaultdict
for kind in ('telemetry','compressible','high_alert','full_retrieval','small_records'):
 with tempfile.TemporaryDirectory() as tmp:
  store=Store(Path(tmp)/'arf.db'); arf=DataPlane(store,'token-for-profiling-only-1','cell-')
  direct=DirectSource(Path(tmp)/'source.db','token-for-profiling-only-1','cell-')
  groups=list(fixtures(4096,kind,2026))
  def req(scope,op,**kwargs):return dict(scope=scope,version='arf/1',token='token-for-profiling-only-1',op=op,**kwargs)
  qs=[]
  for scope,rows,ids in groups:
   assert json.loads(gzip.decompress(arf.process(req(scope,'ingest',events=rows))))['ok']
   assert direct.process(req(scope,'ingest',events=rows))['ok']
   q=req(scope,'query',mode='auto',ids=ids); qs.append(q)
   target=expected(rows,scope,ids)
   verify(json.loads(gzip.decompress(arf.process(q))),target);verify(direct.process(q),target)
  def candidate():
   for q in qs: arf.process(q)
  def tuned():
   for q in qs: response(direct.process(q))
  print('\n== ',kind, flush=True)
  for name,fn in [('ARF',candidate),('tuned source',tuned)]:
   samples=[]
   for _ in range(3):
    start=time.process_time_ns();fn();samples.append((time.process_time_ns()-start)/1e6)
   pr=cProfile.Profile();pr.enable();fn();pr.disable()
   stats=pstats.Stats(pr)
   print(name,'median unprofiled CPU/ms per query',round(statistics.median(samples)/len(qs),4),'profile total',round(stats.total_tt,4),flush=True)
   if name=='ARF':
    interesting=['process','events_for_scope','summary','compressed','encode','validate','digest','compress','dumps','loads','execute','__getattr__','observe','inc']
   else: interesting=['process','response','encode','hashbytes','compress','dumps','loads','execute','fetchall','fetchone']
   for (file,line,func),(cc,nc,tt,ct,callers) in sorted(stats.stats.items(),key=lambda v:v[1][3],reverse=True):
    if func in interesting or 'zlib.compress' in func or '_sqlite3.Connection' in func or 'method \'digest\'' in func or 'method \'hexdigest\'' in func:
     if ct>=.001: print(f"{func:42} {nc:6} self={tt*1000:8.2f} ms  incl={ct*1000:8.2f} ms  {Path(file).name}:{line}")
  store.close();direct.close()
