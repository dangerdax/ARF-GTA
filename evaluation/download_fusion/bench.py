"""Actual TCP loopback, independent processes, exact byte oracle on synthetic packages."""
import argparse
from contextlib import ExitStack
import gzip
import json
import multiprocessing as mp
from pathlib import Path
import platform
import random
import secrets
import socket
import statistics
import time
from .chunker import chunk,build
from .protocol import Cache,Link,Published,MODES,download,sha

def server_process(data,mode,key,token,bandwidth,pipe):
    try:
        t=time.process_time_ns()
        pub=Published(data,key,mode,link_mbps=bandwidth)
        prep=time.process_time_ns()-t
        with socket.socket() as server:
            server.bind(('127.0.0.1',0));server.listen(16);server.settimeout(.1)
            pipe.send({'port':server.getsockname()[1],'publication_cpu_ns':prep})
            while True:
                if pipe.poll() and pipe.recv()=='stop':break
                try:sock,_=server.accept()
                except TimeoutError:continue
                with sock:
                    sock.settimeout(10);link=Link(sock);t=time.process_time_ns()
                    try:
                        outcome=pub.send(link,token);pipe.send({'cpu_ns':time.process_time_ns()-t,'wire_bytes':link.sent+link.received,**outcome})
                    except Exception as e:pipe.send({'error':str(e)})
    except Exception as e:pipe.send({'error':str(e)})
    finally:pipe.close()

class Worker:
    def __init__(self,data,mode,key,token,bandwidth):
        self.pipe,child=mp.Pipe();self.p=mp.Process(target=server_process,args=(data,mode,key,token,bandwidth,child))
        self.p.start();child.close()
        self.info=self.read()
    def read(self):
        if not self.pipe.poll(30):raise TimeoutError('worker timeout')
        result=self.pipe.recv()
        if 'error' in result:raise RuntimeError(result['error'])
        return result
    def close(self):
        if self.p.is_alive():
            try:self.pipe.send('stop')
            except (OSError,EOFError):pass
            self.p.join(2)
            if self.p.is_alive():self.p.terminate();self.p.join()
        self.pipe.close()

def fixtures(seed,size):
    rng=random.Random(seed)
    random_bytes=rng.randbytes(size)
    text=(b'export function run(){return "download";}\n'*(size//42+2))[:size]
    # Incompressible and source-code-like sections, as in a package before archiving.
    mixed=b''.join(text[i:i+65536] if i//65536%2==0 else random_bytes[i:i+65536] for i in range(0,size,65536))
    delta=bytearray(mixed)
    # deterministic sparse block changes (approx 0.8% at 4MiB)
    for i in range(4):
        p=size*(i+1)//5;delta[p:p+8192]=rng.randbytes(8192)
    inserted=mixed[:size//3]+rng.randbytes(8192)+mixed[size//3:]
    archived=gzip.compress(random_bytes,mtime=0)
    return [
        ('cold_source_code',text,None,None),
        ('cold_mixed_package',mixed,None,None),
        ('cold_compressed_archive',archived,None,None),
        ('same_version',mixed,mixed,None),
        ('sparse_update',bytes(delta),mixed,None),
        ('shifted_binary_update',inserted,mixed,None),
        ('resume_75_percent',mixed,mixed,.75),
    ]

def seed_cache(old,fraction,method):
    if old is None or method=='none':return Cache(),0
    t=time.process_time_ns();cache=Cache()
    for m in ('fixed','cdc') if method=='dual' else (method,):
        parts=chunk(old,m)
        if fraction is not None:
            endpoint=0;prefix=[]
            for part in parts:
                endpoint+=len(part)
                if endpoint>len(old)*fraction:break
                prefix.append(part)
            parts=prefix
        cache.update({sha(p):p for p in parts})
    return cache,time.process_time_ns()-t

def summarize(rows):
    out={}
    for mode in MODES:
        xs=[r for r in rows if r['mode']==mode]
        out[mode]={k:statistics.median(r[k] for r in xs) for k in ('wire_bytes','total_cpu_ns','wall_ns','publication_cpu_ns','seed_cache_cpu_ns','missing','chunks')}
        out[mode]['plans']={p:sum(r['plan']==p for r in xs) for p in ('full','chunks')}
        out[mode]['chunkers']={p:sum(r['chunker']==p for r in xs) for p in ('none','fixed','cdc')}
        out[mode]['max_wall_ns']=max(r['wall_ns'] for r in xs)
    return out

def run_case(name,data,old,fraction,rounds,seed,link_mbps):
    print(name, 'bytes',len(data),flush=True)
    pin=sha(data);key=secrets.token_bytes(32);token=secrets.token_hex(32);rng=random.Random(seed)
    rows=[]
    with ExitStack() as stack:
        workers={};seeds={};seed_times={}
        order=list(MODES);rng.shuffle(order)
        for mode in order:
            w=Worker(data,mode,key,token,link_mbps);stack.callback(w.close);workers[mode]=w
            method='none' if mode.startswith('whole_') else 'fixed' if mode=='fixed_zstd' else 'dual' if mode in ('fusion','fusion_balanced','dual_zstd') else 'cdc'
            seeds[mode],seed_times[mode]=seed_cache(old,fraction,method)
        for trial in range(rounds):
            order=list(MODES);rng.shuffle(order)
            for mode in order:
                w=workers[mode];cache=Cache(seeds[mode])
                c0=time.process_time_ns();t0=time.perf_counter_ns()
                artifact,stats=download(w.info['port'],token,key,pin,cache)
                wall=time.perf_counter_ns()-t0;client=time.process_time_ns()-c0
                srv=w.read()
                if artifact!=data or stats['wire_bytes']!=srv['wire_bytes']:raise AssertionError('independent byte or wire oracle')
                rows.append(dict(trial=trial,mode=mode,client_cpu_ns=client,server_cpu_ns=srv['cpu_ns'],total_cpu_ns=client+srv['cpu_ns'],
                    wall_ns=wall,publication_cpu_ns=w.info['publication_cpu_ns'],seed_cache_cpu_ns=seed_times[mode],**stats))
    summary=summarize(rows)
    print(' fusion wire',int(summary['fusion']['wire_bytes']),'vs whole zstd',int(summary['whole_zstd']['wire_bytes']),'vs CDC zstd',int(summary['cdc_zstd']['wire_bytes']),flush=True)
    return dict(workload=name,artifact_bytes=len(data),oracle_verified=len(rows),summary=summary,samples=rows)

def main():
    p=argparse.ArgumentParser();p.add_argument('--seed',type=int,default=3041);p.add_argument('--size-mib',type=int,default=4)
    p.add_argument('--rounds',type=int,default=7);p.add_argument('--link-mbps',type=float,default=100);p.add_argument('--output',required=True);p.add_argument('--artifact',help='benchmark a locally available software file instead of synthetic fixtures')
    a=p.parse_args()
    if not 1<=a.size_mib<=32 or not 1<=a.rounds<=30:p.error('bounds')
    build()
    report=dict(boundary='DEPLOY_MULTIPROCESS_TCP_LOOPBACK',platform=platform.platform(),python=platform.python_version(),seed=a.seed,
                rounds=a.rounds,link_mbps_policy_prior=a.link_mbps,notes='Actual loopback TCP frame bytes and client/server process CPU. Fusion and dual_zstd minimize predicted wire bytes; fusion_balanced uses explicit decode/bandwidth priors. Policy bandwidth is a cost-model input, not physical link shaping. Publication and previous-cache preparation CPU measured separately. Synthetic software-like bytes; raw exact-byte oracle outside timing. Existing chunkers and codecs available to conventional comparators. No external Internet, TLS or power measurements.',rows=[])
    if a.artifact:
        from .protocol import MAX_ARTIFACT
        data=Path(a.artifact).read_bytes()
        if not 0<len(data)<=MAX_ARTIFACT:p.error('artifact size bound')
        report['artifact_name']=Path(a.artifact).name;report['artifact_sha256']=sha(data)
        report['notes']+=' Local unmodified software binary, no actual prior release; same-version and resume tests use exact prefix/cache.'
        cases=[('actual_binary_cold',data,None,None),('actual_binary_same_version',data,data,None),('actual_binary_resume_75_percent',data,data,.75)]
    else:cases=fixtures(a.seed,a.size_mib*1024*1024)
    for name,data,old,fraction in cases:
        report['rows'].append(run_case(name,data,old,fraction,a.rounds,a.seed,a.link_mbps))
    Path(a.output).write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
