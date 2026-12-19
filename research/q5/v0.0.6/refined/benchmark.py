import ctypes as C,hashlib,json,platform,random,sys,time
from pathlib import Path
import numpy as np
from q5 import libraries,METHODS,U,W,ingest_csv,policy
import importlib.util
BASE=Path(__file__).parent.resolve()
spec=importlib.util.spec_from_file_location("oldq5",BASE.parent/"baseline_v5"/"q5.py");oldq5=importlib.util.module_from_spec(spec);spec.loader.exec_module(oldq5)
oldlib,oldad=oldq5.libraries()
spec2=importlib.util.spec_from_file_location("macro",BASE.parent/"q5.py");macro=importlib.util.module_from_spec(spec2);spec2.loader.exec_module(macro)
macrolib,macroad=macro.libraries()
METHODS=dict(METHODS, v5_hybrid=("old",1,1,1,1),v6_macro=("macro",1,1,1,1))
lib,ad=libraries()
def arr(x):return np.asarray(x,dtype=np.uint32)
def ptr(x):return x.ctypes.data_as(U)
def rot(x,k):return (x<<np.uint32(k))|(x>>np.uint32(32-k))
def mix(x):
 x=(x^(x>>np.uint32(16)))*np.uint32(0x7feb352d);x=(x^(x>>np.uint32(15)))*np.uint32(0x846ca68b);return x^(x>>np.uint32(16))
def oracle(raw,nodes,op,threshold):
 n=len(raw);s=raw.astype(np.uint64);lo=raw.copy();hi=raw.copy();over=(raw>=threshold).astype(np.uint32);p=raw.copy() if op else np.zeros(n,dtype=np.uint32)
 if op:
  for j in range(8):p=mix(p+np.uint32(0x9e3779b9+j))
 q=rot(raw^p,11) if op else p.copy()
 t=np.empty((2*n,6),dtype=np.uint64);t[n:]=np.column_stack((s,lo,hi,over,p,q));m=n
 while m>1:
  l=s[::2];r=s[1::2]
  if op:
   c=mix(l.astype(np.uint32)^rot(r.astype(np.uint32),7)^p[::2]^q[1::2]);x=mix(p[::2]+c+rot(q[1::2],3));y=mix(p[1::2]+c+rot(q[::2],13));p=x^rot(y,5);q=q[::2]+q[1::2]+c+x+y
  else:p=p[::2];q=q[::2]
  s=l+r;lo=np.minimum(lo[::2],lo[1::2]);hi=np.maximum(hi[::2],hi[1::2]);over=over[::2]+over[1::2];m//=2;t[m:2*m]=np.column_stack((s,lo,hi,over,p,q))
 return t[nodes].copy()
def trace(n,seed,kind,op,threshold):
 rng=np.random.default_rng(seed+{'sparse':1,'scatter':2,'dense':3,'mixed':4,'repeated':5,'regime':6}[kind])
 raw=rng.integers(0,2**32,n,dtype=np.uint32)
 if kind in ('repeated','regime'):raw=np.tile(raw[:32],n//32)
 v=raw.copy();nodes=arr([1]+rng.integers(1,2*(n//128),31).tolist());expected=[oracle(v,nodes,op,threshold)];updates=[]
 for e in range(12):
  typ=['sparse','scatter','dense'][e%3] if kind=='mixed' else kind
  if kind=='regime':
   idx=arr(np.arange(n));value=rng.integers(0,2**32,n,dtype=np.uint32)
   if e<3 or e>=7:value=np.tile(value[:32],n//32)
  elif kind=='repeated':
   idx=arr(np.arange(n));value=np.tile(rng.integers(0,2**32,32,dtype=np.uint32),n//32)
  else:
   k={'sparse':4,'scatter':n//50,'dense':n//2}[typ];idx=arr(rng.choice(n,k,replace=False));value=rng.integers(0,2**32,k,dtype=np.uint32)
   if e%4==3:value[::4]=v[idx[::4]]
  updates.append((idx,value));v[idx]=value;expected.append(oracle(v,nodes,op,threshold))
 return raw,nodes,updates,expected
def run(method,raw,nodes,updates,expected,op,threshold):
 n=len(raw);typ,b,phase,memo,compact=METHODS[method];prefix='diamond' if typ=='fixed' else 'adaptive';backend=ad if typ=='adaptive' else oldad if typ=='old' else macroad if typ=='macro' else lib
 new,update,query,stat,free=[getattr(backend,prefix+'_'+s) for s in ('new','update','query','stats','free')]
 out=np.empty((len(nodes),6),dtype=np.uint64);stats=(C.c_uint64*23)();outputs=[];receipts=[]
 t=time.process_time_ns();w=time.perf_counter_ns()
 d=new(n,n//512,phase,op,threshold,memo,compact,ptr(raw),*policy(n,method)) if typ=='adaptive' else new(n,n//512,phase,op,threshold,memo,compact,ptr(raw),n*9+4096,1,1) if typ=='macro' else new(n,n//128,phase,op,threshold,memo,compact,ptr(raw)) if typ=='old' else new(n,b,phase,op,threshold,compact,ptr(raw))
 assert d
 try:
  for e in range(len(updates)+1):
   if e:
    idx,val=updates[e-1];assert update(d,len(idx),ptr(idx),ptr(val))==0
   assert query(d,len(nodes),ptr(nodes),out.ctypes.data_as(W))==0
   outputs.append(out.copy());receipts.append(hashlib.sha256(out.astype('<u8',copy=False).tobytes()).hexdigest())
  stat(d,stats)
 finally:free(d)
 cpu=time.process_time_ns()-t;wall=time.perf_counter_ns()-w
 assert all(np.array_equal(a,b) for a,b in zip(outputs,expected)),method
 if typ=='fixed':stats[10]=stats[0]
 assert stats[8]<=stats[9] and stats[12]<=stats[11]
 if typ in ('adaptive','macro'):assert stats[10]<=stats[18] and stats[21]<=stats[20]
 return dict(cpu_ns=cpu,wall_ns=wall,peak_heap_bytes=stats[10],end_heap_bytes=stats[0],leaves=stats[1],joins=stats[2],rebuilds=stats[3],promotions=stats[5],evictions=stats[6],memo_lookups=stats[11],memo_hits=stats[12],memo_on=stats[13],memo_off=stats[14],leaf_transforms=stats[16],budget=stats[18] or None,escapes=stats[19],memo32_lookups=stats[20],memo32_hits=stats[21],allocation_denials=stats[22],hashes=receipts)
def main():
 records=[];threshold=2**31
 for n in (32768,131072):
  for op in (0,1):
   for kind in ('sparse','scatter','dense','mixed','repeated','regime'):
    raw,nodes,updates,expected=trace(n,2143,kind,op,threshold)
    for rep in range(3):
     order=list(METHODS);random.Random(n+op+rep+len(kind)*100).shuffle(order)
     for m in order:records.append(dict(n=n,op=op,kind=kind,rep=rep,split="synthetic",method=m,**run(m,raw,nodes,updates,expected,op,threshold)))
    print(n,op,kind,'passed',flush=True)
 # Actual captured trace is separately labeled, single telemetry task.
 data=ingest_csv(BASE/"host_trace.csv",threshold=100,nodes=[1]);raw=arr(data["values"]);nodes=arr(data["nodes"]);v=raw.copy();updates=[];expected=[oracle(v,nodes,0,100)]
 for batch in data["updates"]:
  idx=arr([x[0] for x in batch]);val=arr([x[1] for x in batch]);updates.append((idx,val));v[idx]=val;expected.append(oracle(v,nodes,0,100))
 for rep in range(3):
  order=list(METHODS);random.Random(102+rep).shuffle(order)
  for m in order:records.append(dict(n=len(raw),op=0,kind="host",rep=rep,split="host",method=m,**run(m,raw,nodes,updates,expected,0,100)))
 print("host trace passed",flush=True)
 Path(sys.argv[1]).write_text(json.dumps(dict(records=records,platform=platform.platform(),python=sys.version,numpy=np.__version__),indent=1))
if __name__=='__main__':main()
