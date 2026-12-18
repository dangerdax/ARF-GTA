"""Physical large-file capacity run. No sparse/zero/repeated fixtures."""
import argparse
import json
from pathlib import Path
import platform
import random
import shutil
import subprocess
import tempfile
import time
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from .access import new_token,token_digest
from .adaptive_bench import serve,public_bytes
from .bench import CTX,invoke,measure,recv
from .chunks import BLOCK,build,file_sha
from .client import download
from .metadata import canonical,key_id
from .store import publish
from .test_support import tls_fixture
from .trust import issue

def pub_child(pipe,store,path,version,priv,base_id):
    try:
        signer=Ed25519PrivateKey.from_private_bytes(priv)
        r=measure(lambda:publish(store,path,'segment-capacity',version,signer,segment_base_release=base_id))
        folder=store/r['release_id']
        pipe.send({**r,'stored_logical_bytes':sum(p.stat().st_size for p in folder.iterdir()),'stored_allocated_bytes':sum(p.stat().st_blocks*512 for p in folder.iterdir()),'metadata_bytes':(folder/'manifest.json').stat().st_size})
    except BaseException as e:pipe.send({'error':str(e)})
    finally:pipe.close()

def get_child(pipe,origin,token,ca,public,root,policy,info,out,state,prior):
    try:
        p=Ed25519PublicKey.from_public_bytes(public);r=Ed25519PublicKey.from_public_bytes(root)
        pipe.send(measure(lambda:download(origin,token,ca,p,info['release_id'],info['sha256'],'segment-capacity',2,out,state,quota=0,previous_path=prior,strategy='segmented-reference',root_public=r,trust_policy=policy,policy_generation=1,link_mbps=1000,rtt_ms=0)))
    except BaseException as e:pipe.send({'error':str(e)})
    finally:pipe.close()

def run(work,mib,seed):
    build()
    with tempfile.TemporaryDirectory(dir=work,prefix='arf-segment-capacity-') as tmp:
        d=Path(tmp);store=d/'store';old=d/'old';new=d/'new';out=d/'out';rng=random.Random(seed)
        with old.open('wb') as f:
            for _ in range(mib):f.write(rng.randbytes(BLOCK))
        shutil.copyfile(old,new)
        with new.open('r+b') as f:
            for i in range(1,9):f.seek(mib*BLOCK*i//9);f.write(rng.randbytes(16384))
        key=Ed25519PrivateKey.generate();offline=Ed25519PrivateKey.generate()
        priv=key.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption())
        policy=issue(offline,'segment-capacity',1,[key_id(key.public_key())])
        v1=invoke(pub_child,store,old,1,priv,None,timeout=600)
        print('Base published',v1,flush=True)
        v2=invoke(pub_child,store,new,2,priv,v1['release_id'],timeout=600)
        print('Update published',v2,flush=True)
        assert v2['segment_status']=='retained' and v2['sha256']==file_sha(new)
        acl=d/'acl';token=new_token()
        acl.write_bytes(canonical({'schema':'arf-acl/1','generation':1,'clients':[{'id':'capacity','token_sha256':token_digest(token),'release_ids':[v1['release_id'],v2['release_id']],'expires':int(time.time())+3600,'concurrency':1,'requests_per_minute':60000}]}));acl.chmod(0o600)
        ca,cert,tlskey=tls_fixture(d/'tls')
        a,b=CTX.Pipe();srv=CTX.Process(target=serve,args=(b,store,cert,tlskey,acl,0,0,True));srv.start();b.close()
        try:
            origin=recv(a)['origin'];a.send('snapshot');before=recv(a)
            r=invoke(get_child,origin,token,ca,public_bytes(key),public_bytes(offline),policy,v2,out,d/'state',old,timeout=600)
            a.send('snapshot');after=recv(a)
            subprocess.run(['cmp','-s',str(new),str(out)],check=True)
            print('Capacity exact',r,flush=True);a.send('stop');srv.join(10)
        finally:
            if srv.is_alive():srv.kill();srv.join()
            a.close()
        return {'boundary':'actual TLS separate processes, forced segmented path; physical random file with eight 16 KiB modifications; prior local file; no speed comparison',
                'platform':platform.platform(),'mib':mib,'seed':seed,'base_publication':v1,'update_publication':v2,
                'client':r,'server_cpu_ns':after['cpu_ns']-before['cpu_ns'],'server_peak_rss_kib':after['peak_rss_kib'],
                'physical_source_bytes':old.stat().st_blocks*512,'physical_output_bytes':out.stat().st_blocks*512,'oracle':'PASS'}
def main():
    p=argparse.ArgumentParser();p.add_argument('--mib',type=int,default=1024);p.add_argument('--seed',type=int,default=1457283);p.add_argument('--work-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if not 16<=a.mib<=2048:p.error('capacity test limit 16–2048 MiB')
    a.output.write_text(json.dumps(run(a.work_dir,a.mib,a.seed),indent=2)+'\n')
if __name__=='__main__':main()
