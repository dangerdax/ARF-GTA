"""Local Q5 software runner. Requires Python 3 and a C compiler (Linux tested)."""
import argparse,csv,ctypes as C,hashlib,io,json,os,resource,subprocess,sys,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
U=C.POINTER(C.c_uint32);W=C.POINTER(C.c_uint64)
NMAX=1<<20
METHODS={'dense128':('fixed',128,0,0,0),'dense_compact':('fixed',128,0,0,1),'full':('fixed',1,3,0,0),'flat4_compact':('fixed',4,3,0,1),'flat32_compact':('fixed',32,3,0,1),'auto_flat':('adaptive',1,0,1,1),'q5_auto':('adaptive',1,1,1,1),'q5_noescape':('adaptive',1,1,1,1),'q5_memo4':('adaptive',1,1,1,1),'q5_tight':('adaptive',1,1,1,1),'flat_tight':('adaptive',1,0,1,1)}
def policy(n,method):
    return (n*11//2+4096 if method.endswith('tight') else n*9+4096, int(method!='q5_noescape'), int(method!='q5_memo4'))

def build():
    for code,lib in [('engine.c','libq5.so'),('fixed.c','libfixed.so')]:
        subprocess.run([os.environ.get('CC','cc'),'-O3','-std=c11','-Wall','-Wextra','-Werror','-fPIC','-shared',str(HERE/code),'-o',str(HERE/lib)],check=True)
def libraries():
    lib=C.CDLL(str(HERE/'libfixed.so'));ad=C.CDLL(str(HERE/'libq5.so'))
    lib.diamond_new.argtypes=[C.c_uint32]*6+[U];lib.diamond_new.restype=C.c_void_p
    ad.adaptive_new.argtypes=[C.c_uint32]*7+[U,C.c_uint64,C.c_uint32,C.c_uint32];ad.adaptive_new.restype=C.c_void_p
    for obj,prefix in [(lib,'diamond'),(ad,'adaptive')]:
        fn=getattr(obj,prefix+'_update');fn.argtypes=[C.c_void_p,C.c_uint32,U,U];fn.restype=C.c_int
        fn=getattr(obj,prefix+'_query');fn.argtypes=[C.c_void_p,C.c_uint32,U,W];fn.restype=C.c_int
        fn=getattr(obj,prefix+'_stats');fn.argtypes=[C.c_void_p,W];fn.restype=None
        fn=getattr(obj,prefix+'_free');fn.argtypes=[C.c_void_p];fn.restype=None
    return lib,ad
def uint(x,maxv=0xffffffff):
    if type(x) is not int or not 0<=x<=maxv:raise ValueError('integer outside allowed range')
    return x
def arr(x):return (C.c_uint32*len(x))(*x)
FIELDS=('sum','min','max','count_ge_threshold','fingerprint_p','fingerprint_q')
STATFIELDS=('current_native_heap_bytes','leaf_evaluations','joins','dense_rebuilds','epoch','promotions','evictions','checkpoint_hits','peak_resident_cells','capacity','peak_native_heap_bytes','memo_lookups','memo_hits','memo_activations','memo_deactivations','memo_on','leaf_transforms','compact_leaf_cache','native_budget_bytes','dense_escapes','memo32_lookups','memo32_hits','allocation_denials')
def execute(data,method,verify=False):
    if not isinstance(data,dict):raise ValueError('expected JSON object')
    raw=data['values'];n=len(raw)
    if not isinstance(raw,list) or n<128 or n>NMAX or n&(n-1):raise ValueError('values length must be a power of two, 128..1048576')
    raw=[uint(x) for x in raw];threshold=uint(data.get('threshold',100));op={'telemetry':0,'fingerprint':1}[data.get('task','telemetry')]
    nodes=data.get('nodes',[1]);updates=data.get('updates',[])
    if not isinstance(nodes,list) or not 1<=len(nodes)<=1024 or not isinstance(updates,list) or len(updates)>4096:raise ValueError('bad nodes or updates')
    for j in nodes:
        if not 1<=uint(j)<2*(n//128):raise ValueError('query scopes must cover at least 128 aligned values')
    batches=[]
    for b in updates:
        if not isinstance(b,list) or len(b)>n:raise ValueError('invalid update batch')
        ix,vs=[],[]
        for pair in b:
            if not isinstance(pair,list) or len(pair)!=2:raise ValueError('updates must be [index,value]')
            ix.append(uint(pair[0],n-1));vs.append(uint(pair[1]))
        batches.append((arr(ix),arr(vs)))
    initial=arr(raw);q=arr(nodes);out=(C.c_uint64*(6*len(nodes)))();stats=(C.c_uint64*23)()
    lib,ad=libraries();typ,b,phase,memo,compact=METHODS[method]
    prefix='adaptive' if typ=='adaptive' else 'diamond';backend=ad if prefix=='adaptive' else lib
    new,update,query,stat,free=[getattr(backend,prefix+'_'+s) for s in ('new','update','query','stats','free')]
    results=[];t=time.process_time_ns();wall=time.perf_counter_ns()
    d=new(n,n//512,phase,op,threshold,memo,compact,initial,*policy(n,method)) if typ=='adaptive' else new(n,b,phase,op,threshold,compact,initial)
    if not d:raise RuntimeError('engine allocation failed')
    try:
        for epoch in range(len(batches)+1):
            if epoch:
                ix,vs=batches[epoch-1]
                if update(d,len(ix),ix,vs):raise RuntimeError('update failed')
            if query(d,len(nodes),q,out):raise RuntimeError('query failed')
            values=list(out);receipt=hashlib.sha256(b''.join(x.to_bytes(8,'little') for x in values)).hexdigest()
            results.append({'epoch':epoch,'receipt_sha256':receipt,'queries':[{'node':j,**dict(zip(FIELDS,values[6*i:6*i+6]))} for i,j in enumerate(nodes)]})
        stat(d,stats)
    finally:free(d)
    cpu=time.process_time_ns()-t;wallns=time.perf_counter_ns()-wall
    if typ=='fixed':stats[10]=stats[0]
    if verify:
        # independent scalar verification outside measured native execution
        for e,r in enumerate(results):
            if e:
                for ix,v in updates[e-1]:raw[ix]=v
            for j,v in zip(nodes,r['queries']):
                level=j.bit_length()-1;length=n>>level;start=(j-(1<<level))*length
                a=raw[start:start+length];expected=(sum(a),min(a),max(a),sum(x>=threshold for x in a))
                if tuple(v[k] for k in FIELDS[:4])!=expected:raise AssertionError('telemetry mismatch')
                if op:
                    p,q=reference_fingerprint(a)
                    if (v['fingerprint_p'],v['fingerprint_q'])!=(p,q):raise AssertionError('fingerprint mismatch')
    return {'version':'0.0.6','engine':method,'task':data.get('task','telemetry'),'size':n,'threshold':threshold,'verified_scalar':verify,'cpu_ns':cpu,'wall_ns':wallns,'process_peak_rss_kib_linux':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'energy_joules':None,'stats':dict(zip(STATFIELDS,stats)),'snapshots':results}
def reference_fingerprint(a):
    mask=0xffffffff
    def rot(x,k):return ((x<<k)&mask)|(x>>(32-k))
    def mix(x):
        x&=mask;x=((x^(x>>16))*0x7feb352d)&mask;x=((x^(x>>15))*0x846ca68b)&mask;return x^(x>>16)
    t=[]
    for x in a:
        y=x
        for i in range(8):y=mix(y+0x9e3779b9+i)
        t.append((x,y,rot(x^y,11)))
    while len(t)>1:
        out=[]
        for x,y in zip(t[::2],t[1::2]):
            c=mix(x[0]^rot(y[0],7)^x[1]^y[2]);l=mix(x[1]+c+rot(y[2],3));r=mix(y[1]+c+rot(x[2],13))
            out.append(((x[0]+y[0])&mask,l^rot(r,5),(x[2]+y[2]+c+l+r)&mask))
        t=out
    return t[0][1:]
def ingest_csv(path,task='telemetry',threshold=100,nodes=None,content=None):
    if content is None:
        if path.stat().st_size>64*1024*1024:raise ValueError('CSV over 64 MiB')
        content=path.read_bytes()
    if len(content)>64*1024*1024:raise ValueError('CSV over 64 MiB')
    initial=[];updates=[];epoch=0
    with io.StringIO(content.decode('utf-8'),newline='') as f:
        rd=csv.reader(f,strict=True)
        if next(rd,None)!=['epoch','index','value']:raise ValueError('CSV header must be epoch,index,value')
        for row in rd:
            if len(row)!=3 or any(not x.isascii() or not x.isdecimal() or len(x)>10 for x in row):raise ValueError('CSV fields must be bounded unsigned decimal integers')
            e,i,v=map(int,row);uint(e,4096);uint(i,NMAX-1);uint(v)
            if e<epoch or e>epoch+1:raise ValueError('CSV epochs must be consecutive and ordered')
            if e!=epoch:epoch=e;updates.append([])
            if e==0:
                if i!=len(initial):raise ValueError('initial indexes must be consecutive from 0')
                initial.append(v)
                if len(initial)>NMAX:raise ValueError('initial length too large')
            else:
                if i>=len(initial) or len(updates[-1])>=len(initial):raise ValueError('invalid update index/batch')
                updates[-1].append([i,v])
    if not initial:raise ValueError('CSV has no initial values')
    return dict(values=initial,updates=updates,task=task,threshold=threshold,nodes=nodes or [1])
def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True);sub.add_parser('build')
    r=sub.add_parser('run');r.add_argument('file',type=Path);r.add_argument('--engine',choices=METHODS,default='q5_auto');r.add_argument('--verify',action='store_true');r.add_argument('--output',type=Path);r.add_argument('--task',choices=['telemetry','fingerprint'],default='telemetry');r.add_argument('--threshold',type=int,default=100);r.add_argument('--nodes',type=int,nargs='+',default=[1])
    a=p.parse_args()
    if a.cmd=='build':build();return
    try:
        if a.file.stat().st_size>64*1024*1024:raise ValueError('input over 64 MiB')
        content=a.file.read_bytes()
        if len(content)>64*1024*1024:raise ValueError('input over 64 MiB')
        data=ingest_csv(a.file,a.task,a.threshold,a.nodes,content) if a.file.suffix.lower()=='.csv' else json.loads(content)
        result=execute(data,a.engine,a.verify);result['input_sha256']=hashlib.sha256(content).hexdigest()
        x=json.dumps(result,indent=2)
        if a.output:
            with a.output.open('x') as f:f.write(x+'\n')
        else:print(x)
    except (ValueError,KeyError,TypeError,RuntimeError,OSError,csv.Error) as e:p.exit(2,f'Q5: {e}\n')
if __name__=='__main__':main()
