"""Capture actual host scheduler ticks and memory counters; not customer data."""
import csv,hashlib,json,time
from pathlib import Path
base=Path(__file__).resolve().parent
def read():
 d={}
 for line in Path('/proc/stat').read_text().splitlines():
  fields=line.split()
  if fields and fields[0].startswith('cpu') and fields[0][3:].isdigit():
   for i,v in enumerate(fields[1:9]):d[f'{fields[0]}:tick{i}']=int(v)
 for line in Path('/proc/meminfo').read_text().splitlines():
  f=line.split()
  if len(f)==3 and f[2]=='kB' and f[0].rstrip(':') in {'MemTotal','MemFree','MemAvailable','Buffers','Cached','SwapCached','SwapTotal','SwapFree','Dirty','Writeback','AnonPages','Slab'}:d['mem:'+f[0].rstrip(':')]=int(f[1])
 return d
a=read();labels=sorted(a);n=1<<(len(labels)-1).bit_length();n=max(n,128);prev=None;samples=[];start=time.monotonic_ns()
with (base/'host_trace.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['epoch','index','value'])
 for e in range(13):
  if e:
   # actual CPU work; no generated readings presented as measured telemetry
   end=time.monotonic()+.035;v=b'Q5 sample'
   while time.monotonic()<end:v=hashlib.sha256(v).digest()
  d=read();assert all(k in d for k in labels)
  values=[d[k]-a[k] if ':tick' in k else d[k] for k in labels]+[0]*(n-len(labels))
  assert all(0<=v<=0xffffffff for v in values)
  rows=[(e,i,v) for i,v in enumerate(values) if prev is None or prev[i]!=v]
  if not rows:rows=[(e,0,values[0])]
  w.writerows(rows);samples.append(dict(epoch=e,elapsed_ns=time.monotonic_ns()-start,updates=len(rows)));prev=values
meta=dict(source='/proc/stat per-CPU first 8 cumulative tick-counter deltas relative to first read; /proc/meminfo selected physical memory/swap counters KiB absolute; VmallocTotal out of uint32 range excluded explicitly, heterogeneous counters; zero padding',labels=labels,padded_length=n,samples=samples,sha256=hashlib.sha256((base/'host_trace.csv').read_bytes()).hexdigest(),scope='local sandbox host counters, benchmark replay only; not field telemetry; mixed-unit sum is a mathematical verification checksum, not meaningful physical quantity')
(base/'host_trace_meta.json').write_text(json.dumps(meta,indent=2))
print(n,len(labels),'channels',len(samples),'snapshots')
