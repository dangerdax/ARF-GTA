"""Research signed reference-delta proof against the same original release pairs."""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path
import time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fusion_release.adaptive_bench import cases
from fusion_release.metadata import canonical,IntegrityError
from .reference_patch import make_patch,apply_patch,sha,LIMIT
from .external_patch_bench import TESTS

def run(seed,mib,pair_dir,steady):
    rows=[];denials=[];key=Ed25519PrivateKey.generate();wrong=Ed25519PrivateKey.generate()
    with tempfile.TemporaryDirectory(prefix='arf-signed-reference-') as td:
        root=Path(td)
        for name,old,new in cases(root,seed,mib,pair_dir):
            if name not in TESTS or old is None:continue
            # Explicitly bounded offline prototype, no large file decoder claims.
            with old.open('rb') as f:base=f.read(LIMIT+1)
            with new.open('rb') as f:target=f.read(LIMIT+1)
            assert len(base)<=LIMIT and len(target)<=LIMIT
            matched=next(c for c in steady['cases'] if c['case']==name)
            assert matched['previous_sha256']==sha(base) and matched['artifact_sha256']==sha(target)
            start=time.process_time_ns();meta,sig,patch=make_patch(base,target,key);enc_cpu=time.process_time_ns()-start
            start=time.process_time_ns();decoded=apply_patch(base,meta,sig,patch,key.public_key(),sha(target));dec_cpu=time.process_time_ns()-start
            out=root/'reconstructed';out.write_bytes(decoded);subprocess.run(['cmp','-s',new,out],check=True)
            payload=min(x['http_body_bytes']-matched['publication']['metadata_bytes'] for x in matched['trials'] if x['forced_strategy']=='auto-learn')
            rows.append({'case':name,'base_sha256':sha(base),'target_sha256':sha(target),'target_bytes':len(target),'patch_bytes':len(patch),
                         'signed_patch_bundle_bytes':len(meta)+len(sig)+len(patch),'guarded_payload_bytes':payload,'publisher_cpu_ns':enc_cpu,'decoder_cpu_ns':dec_cpu,'oracle':'PASS'})
            # Attack the decoder, including correctly signed but malformed/trailing inputs.
            def changed(b):return bytes([b[0]^1])+b[1:]
            def signed_change(**kw):
                m=json.loads(meta);m.update(kw);r=canonical(m);return r,key.sign(r)
            trailing=patch+b'junk';tm,ts=signed_change(patch_bytes=len(trailing),patch_sha256=sha(trailing))
            oversized,oversig=signed_change(target_bytes=LIMIT+1)
            badpin,badsig=signed_change(target_sha256='0'*64)
            attacks=[('wrong-base',changed(base),meta,sig,patch,key.public_key(),sha(target)),
                     ('tampered-patch',base,meta,sig,changed(patch),key.public_key(),sha(target)),
                     ('wrong-signer',base,meta,sig,patch,wrong.public_key(),sha(target)),
                     ('tampered-metadata',base,changed(meta),sig,patch,key.public_key(),sha(target)),
                     ('signed-trailing-data',base,tm,ts,trailing,key.public_key(),sha(target)),
                     ('signed-oversize',base,oversized,oversig,patch,key.public_key(),sha(target)),
                     ('wrong-target-pin',base,meta,sig,patch,key.public_key(),'0'*64),
                     ('signed-false-target',base,badpin,badsig,patch,key.public_key(),'0'*64)]
            for label,*args in attacks:
                try:apply_patch(*args)
                except IntegrityError:denials.append({'case':name,'scenario':label,'oracle':'DENIED'})
                else:raise AssertionError(f'accepted {label}')
    return {'boundary':'RESEARCH_OFFLINE: bounded <=8 MiB in-memory exact-base signed reference-patch prototype, not served over HTTPS or integrated with release authorization/freshness. CPU fields are descriptive only.',
            'seed':seed,'size_mib':mib,'trials':rows,'negative_tests':denials}
def main():
    p=argparse.ArgumentParser();p.add_argument('--seed',type=int,default=62831);p.add_argument('--mib',type=int,default=4);p.add_argument('--pair-dir');p.add_argument('--steady',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if not 2<=a.mib<=7:p.error('bounded prototype')
    r=run(a.seed,a.mib,a.pair_dir,json.loads(a.steady.read_text()));a.output.write_text(json.dumps(r,indent=2)+'\n')
    for t in r['trials']:print(t['case'],t['patch_bytes'],t['signed_patch_bundle_bytes'],t['guarded_payload_bytes'],t['oracle'])
    print('Negative cases denied:',len(r['negative_tests']))
if __name__=='__main__':main()
