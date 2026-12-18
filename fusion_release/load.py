"""Short 100-principal concurrent HTTPS smoke; not a soak or WAN test."""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
import json
import multiprocessing as mp
from pathlib import Path
import platform
import random
import resource
import subprocess
import tempfile
import threading
import time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .access import token_digest,new_token
from .chunks import build,BLOCK
from .metadata import key_id,canonical
from .store import publish
from .server import Server
from .client import download
from .trust import issue
from .test_support import tls_fixture

CTX=mp.get_context('spawn')
def serve(pipe,root,cert,key,acl,connections):
    try:
        with Server(('127.0.0.1',0),root,None,cert,key,max_connections=connections,timeout_seconds=60,access_file=acl) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            start=time.process_time_ns()
            pipe.send({'origin':f'https://localhost:{server.server_address[1]}'})
            pipe.recv();server.shutdown();thread.join(5)
            pipe.send({'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'cpu_ns':time.process_time_ns()-start})
    except BaseException as e:pipe.send({'error':str(e)})
    finally:pipe.close()

def percentile(values,p):
    if not values:return None
    from math import ceil
    return sorted(values)[max(0,ceil(len(values)*p)-1)]

def run(n,mib):
    build()
    with tempfile.TemporaryDirectory(prefix='arf-load-') as td:
        d=Path(td);src=d/'source';src.write_bytes(random.Random(119).randbytes(mib*BLOCK))
        root=Ed25519PrivateKey.generate();signer=Ed25519PrivateKey.generate()
        info=publish(d/'store',src,'load-pair',1,signer)
        policy=issue(root,'load-pair',1,[key_id(signer.public_key())])
        ca,cert,key=tls_fixture(d/'tls')
        tokens=[new_token() for _ in range(n)]
        acl={'schema':'arf-acl/1','generation':1,'clients':[{'id':f'client-{i}','token_sha256':token_digest(t),
                'release_ids':[info['release_id']],'expires':int(time.time())+900,'concurrency':1,'requests_per_minute':600} for i,t in enumerate(tokens)]}
        path=d/'acl.json';path.write_bytes(canonical(acl));path.chmod(0o600)
        a,b=CTX.Pipe();server=CTX.Process(target=serve,args=(b,d/'store',cert,key,path,min(128,n+8)));server.start();b.close()
        try:
            if not a.poll(30):raise TimeoutError('server startup')
            ready=a.recv()
            if 'error'in ready:raise RuntimeError(ready['error'])
            gate=threading.Barrier(n,timeout=45)
            def catch(i):
                try:
                    gate.wait();start=time.perf_counter_ns()
                    out=d/f'out-{i}'
                    stats=download(ready['origin'],tokens[i],ca,signer.public_key(),info['release_id'],info['sha256'],'load-pair',1,
                        out,d/f'state-{i}',quota=0,trust_policy=policy,root_public=root.public_key(),policy_generation=1)
                    subprocess.run(['cmp','-s',str(src),str(out)],check=True)
                    return {'i':i,'wall_ns':time.perf_counter_ns()-start,'http_body_bytes':stats['http_body_bytes'],'oracle':'PASS'}
                except BaseException as exc:return {'i':i,'error':type(exc).__name__}
            start=time.perf_counter_ns()
            with ThreadPoolExecutor(max_workers=n) as pool:rows=list(pool.map(catch,range(n)))
            elapsed=time.perf_counter_ns()-start
            a.send('stop')
            if not a.poll(30):raise TimeoutError('server stop')
            stats=a.recv();server.join(10)
            passing=[r for r in rows if r.get('oracle')=='PASS']
            vals=[r['wall_ns']/1e9 for r in passing]
            return {'clients':n,'artifact_bytes':info['size'],'pass_count':len(passing),'fail_count':n-len(passing),
                'wall_seconds':elapsed/1e9,'p50_s':percentile(vals,.5),'p95_s':percentile(vals,.95),'p99_s':percentile(vals,.99),
                'http_response_body_bytes':sum(r['http_body_bytes'] for r in passing),'server':stats,'results':rows}
        finally:
            if server.is_alive():server.kill();server.join()
            a.close()
def main():
    p=argparse.ArgumentParser();p.add_argument('--clients',type=int,default=100);p.add_argument('--mib',type=int,default=1);p.add_argument('--output',required=True);a=p.parse_args()
    if not 1<=a.clients<=120 or not 1<=a.mib<=4:p.error('bounded smoke: <=120 clients, <=4 MiB artifact')
    d={'boundary':'separate HTTPS service process; loopback; concurrent threads, distinct credentials and client state, exact cmp oracle; short smoke',
       'python':platform.python_version(),'platform':platform.platform(),'result':run(a.clients,a.mib)}
    Path(a.output).write_text(json.dumps(d,indent=2)+'\n')
    print({k:v for k,v in d['result'].items() if k!='results'})
    if d['result']['fail_count']:raise SystemExit(1)
if __name__=='__main__':main()
