"""Large logical artifact capacity experiment; sparse input, real TLS full transfer.

Generated data contains 64 MiB nonzero pseudorandom content and otherwise
zero-filled regions. No claim that this is an incompressible package or WAN.
"""
import argparse
import json
from pathlib import Path
import platform
import random
import resource
import secrets
import subprocess
import tempfile
import time
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .bench import CTX,invoke,recv,publish_child,serve_child,client_child
from .chunks import BLOCK,MAX_ARTIFACT,build,file_sha
from .test_support import tls_fixture

def run(gib,seed):
    build();size=gib*1024**3
    with tempfile.TemporaryDirectory(prefix='arf-capacity-') as td:
        root=Path(td);source=root/'large.bin';rng=random.Random(seed)
        with source.open('wb') as f:
            f.truncate(size)
            # Distributed non-zero blocks, including a final non-zero byte.
            for i in range(64):
                offset=(size-BLOCK)*i//63
                f.seek(offset);f.write(rng.randbytes(BLOCK))
            f.flush()
        k=Ed25519PrivateKey.generate()
        private=k.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption())
        public=k.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        ca,cert,tlskey=tls_fixture(root/'tls');token=secrets.token_hex(32)
        info=invoke(publish_child,root/'store',source,1,private,timeout=1200)
        print('Publication:',info,flush=True)
        published=root/'store'/info['release_id']/'artifact'
        assert published.stat().st_size==size
        a,b=CTX.Pipe();server=CTX.Process(target=serve_child,args=(b,root/'store',token,cert,tlskey));server.start();b.close()
        try:
            origin=recv(a,timeout=600)['origin'];out=root/'verified.bin'
            stats=invoke(client_child,origin,token,ca,public,info,out,root/'state',True,timeout=1200)
            assert out.stat().st_size==size
            subprocess.run(['cmp','-s',str(source),str(out)],check=True)
            print('Exact full TLS transfer:',stats,flush=True)
            a.send('stop');metrics=recv(a,timeout=600);server.join(10)
            return {'logical_bytes':size,'nonzero_blocks':64,'seed':seed,'source_allocated_bytes':source.stat().st_blocks*512,
                    'published_allocated_bytes':published.stat().st_blocks*512,'output_allocated_bytes':out.stat().st_blocks*512,
                    'manifest_bytes':(published.parent/'manifest.json').stat().st_size,'publication':info,
                    'client':stats,'server':metrics,'oracle':'independent cmp byte equality PASS'}
        finally:
            if server.is_alive():server.kill();server.join()
            a.close()
def main():
    p=argparse.ArgumentParser();p.add_argument('--gib',type=int,choices=[1,10,50],required=True);p.add_argument('--seed',type=int,default=8172);p.add_argument('--output',required=True);a=p.parse_args()
    d={'boundary':'separate Linux processes; real HTTPS loopback; sparse zero-rich generated artifact, full uncompressed transfer; body bytes not wire bytes',
       'platform':platform.platform(),'python':platform.python_version(),'result':run(a.gib,a.seed)}
    Path(a.output).write_text(json.dumps(d,indent=2)+'\n')
if __name__=='__main__':main()
