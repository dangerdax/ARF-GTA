"""Separate-process streaming HTTPS capacity and sparse-update experiment."""
import argparse
import json
import multiprocessing as mp
from pathlib import Path
import platform
import random
import resource
import secrets
import shutil
import subprocess
import tempfile
import threading
import time

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from .chunks import BLOCK,build,file_sha
from .store import publish
from .server import Server
from .client import download
from .test_support import tls_fixture

CTX=mp.get_context('spawn')
def measure(fn):
    cpu=time.process_time_ns();wall=time.perf_counter_ns()
    info=fn()
    return {**info,'cpu_ns':time.process_time_ns()-cpu,'wall_ns':time.perf_counter_ns()-wall,'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
def publish_child(pipe,root,source,version,key):
    try:pipe.send(measure(lambda:publish(root,source,'capacity-test',version,Ed25519PrivateKey.from_private_bytes(key))))
    except BaseException as exc:pipe.send({'error':str(exc)})
    finally:pipe.close()
def serve_child(pipe,root,token,cert,key):
    try:
        with Server(('127.0.0.1',0),root,token,cert,key) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            cpu=time.process_time_ns()
            pipe.send({'origin':f'https://localhost:{server.server_address[1]}'})
            pipe.recv();server.shutdown();thread.join(3)
            pipe.send({'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'cpu_ns':time.process_time_ns()-cpu})
    except BaseException as exc:pipe.send({'error':str(exc)})
    finally:pipe.close()
def client_child(pipe,origin,token,ca,pubkey,info,output,state,whole):
    try:
        result=measure(lambda:download(origin,token,ca,Ed25519PublicKey.from_public_bytes(pubkey),info['release_id'],info['sha256'],info['project'],info['version'],output,state,quota=0,whole=whole))
        pipe.send(result)
    except BaseException as exc:pipe.send({'error':str(exc)})
    finally:pipe.close()
def recv(pipe,timeout=180):
    if not pipe.poll(timeout):raise TimeoutError('child did not complete')
    out=pipe.recv()
    if 'error' in out:raise RuntimeError(out['error'])
    return out
def invoke(fn,*args,timeout=180):
    a,b=CTX.Pipe()
    p=CTX.Process(target=fn,args=(b,*args));p.start();b.close()
    try:
        result=recv(a,timeout=timeout);p.join(10)
        if p.exitcode!=0:raise RuntimeError(f'worker exit {p.exitcode}')
        return result
    finally:
        if p.is_alive():p.kill();p.join()
        a.close()
def run(mib,seed,updates):
    build()
    with tempfile.TemporaryDirectory(prefix='arf-streaming-') as td:
        root=Path(td);store=root/'releases';src=root/'software-v1.bin'
        rng=random.Random(seed)
        with src.open('wb') as f:
            for _ in range(mib):f.write(rng.randbytes(BLOCK))
        original_hash=file_sha(src)
        key=Ed25519PrivateKey.generate()
        priv=key.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption())
        pub=key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        ca,cert,tlskey=tls_fixture(root/'tls');token=secrets.token_hex(32)
        first=invoke(publish_child,store,src,1,priv)
        if first['sha256']!=original_hash:raise AssertionError('publication hash mismatch')
        print('Published v1',first['size'],'bytes; publisher peak KiB',first['peak_rss_kib'],flush=True)
        second=None
        if updates:
            src2=root/'software-v2.bin';shutil.copyfile(src,src2)
            with src2.open('r+b') as f:
                for i in range(1,5):f.seek((mib*BLOCK*i)//5);f.write(rng.randbytes(16*1024))
            second=invoke(publish_child,store,src2,2,priv)
            print('Published sparse v2',second['size'],'bytes',flush=True)
        a,b=CTX.Pipe();server=CTX.Process(target=serve_child,args=(b,store,token,cert,tlskey))
        server.start();b.close()
        try:
            origin=recv(a)['origin'];out=root/'installed.bin'
            cold=invoke(client_child,origin,token,ca,pub,first,out,root/'client-state',False)
            subprocess.run(['cmp','-s',str(src),str(out)],check=True)
            print('Exact cold HTTPS transfer',cold,flush=True)
            result={'first_publication':first,'cold':cold}
            if second:
                delta=invoke(client_child,origin,token,ca,pub,second,out,root/'client-state',False)
                subprocess.run(['cmp','-s',str(src2),str(out)],check=True)
                print('Exact sparse update',delta,flush=True)
                direct=root/'direct.bin'
                whole=invoke(client_child,origin,token,ca,pub,second,direct,root/'direct-state',True)
                subprocess.run(['cmp','-s',str(src2),str(direct)],check=True)
                print('Exact direct control',whole,flush=True)
                result.update(second_publication=second,delta=delta,whole_control=whole,
                    response_body_reduction_pct=100*(1-delta['http_body_bytes']/whole['http_body_bytes']))
            a.send('stop');result['server']=recv(a);server.join(10)
            return result
        finally:
            if server.is_alive():server.kill();server.join()
            a.close()
def main():
    p=argparse.ArgumentParser();p.add_argument('--mib',type=int,default=1024);p.add_argument('--seed',type=int,default=71933);p.add_argument('--no-update',action='store_true');p.add_argument('--output',required=True)
    a=p.parse_args()
    if not 16<=a.mib<=2048:p.error('experiment size 16–2048 MiB')
    d={'boundary':'separate Linux processes, actual HTTPS loopback, no WAN shaping','size_mib':a.mib,'seed':a.seed,
       'notes':'Pseudo-random file, four 16 KiB in-place edits. Direct control is signed raw HTTPS, not equal optimized delta/Zstd. Counts are application HTTP response-body bytes (including manifest), not TLS/TCP wire. Peak RSS Linux ru_maxrss for each process; CPU and wall include client verification and previous-artifact scanning. Server CPU aggregate across requests. Full independent byte comparison via cmp; cache quota disabled for capacity run.',
       'platform':platform.platform(),'python':platform.python_version()}
    d['result']=run(a.mib,a.seed,not a.no_update)
    Path(a.output).write_text(json.dumps(d,indent=2)+'\n')
if __name__=='__main__':main()
