"""Independent Zstandard CLI reference-delta size comparison; offline boundary."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from fusion_release.adaptive_bench import cases
from fusion_release.chunks import file_sha

TESTS={'sparse-random-update','shifted-mixed-update','unrelated-compressible','real-arf-tar'}

def run(seed,mib,pair_dir,steady):
    zstd=shutil.which('zstd')
    if not zstd:raise SystemExit('zstd CLI unavailable')
    ver=subprocess.check_output([zstd,'--version'],text=True).strip()
    rows=[]
    with tempfile.TemporaryDirectory(prefix='arf-external-patch-') as td:
        root=Path(td)
        for name,old,new in cases(root,seed,mib,pair_dir):
            if name not in TESTS or old is None:continue
            matched=next(c for c in steady['cases'] if c['case']==name)
            assert matched['previous_sha256']==file_sha(old) and matched['artifact_sha256']==file_sha(new)
            # Raw encoded artifact payload only (not manifest, HTTP/TLS or a signed base binding).
            trials=[x for x in matched['trials'] if x['forced_strategy']=='auto-learn']
            sizes={x['http_body_bytes']-matched['publication']['metadata_bytes'] for x in trials}
            for level in (3,9):
                patch=root/'delta.zst';restored=root/'restored.bin'
                subprocess.run([zstd,'-q','-f',f'-{level}',f'--patch-from={old}',str(new),'-o',str(patch)],check=True,timeout=60)
                subprocess.run([zstd,'-q','-f','-d',f'--patch-from={old}',str(patch),'-o',str(restored)],check=True,timeout=60)
                subprocess.run(['cmp','-s',str(new),str(restored)],check=True,timeout=60)
                rows.append({'case':name,'level':level,'base_sha256':file_sha(old),'artifact_sha256':file_sha(new),
                     'artifact_bytes':new.stat().st_size,'patch_bytes':patch.stat().st_size,
                     'arf_guarded_payload_min':min(sizes),'arf_guarded_payload_max':max(sizes),
                     'patch_over_min_arf_payload':patch.stat().st_size/min(sizes) if min(sizes)>0 else None,'oracle':'PASS'})
    return {'boundary':'EXTERNAL_PATCH_OFFLINE: standalone zstd reference patch creation+decode+cmp; encoded bytes only, no wire or manifest/authorization; no CPU comparison. Does not establish deployment superiority.',
            'version':ver,'seed':seed,'size_mib':mib,'trials':rows}
def main():
    p=argparse.ArgumentParser();p.add_argument('--seed',type=int,default=62831);p.add_argument('--mib',type=int,default=4);p.add_argument('--pair-dir');p.add_argument('--steady',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
    if not 2<=a.mib<=16:p.error('bounded test')
    r=run(a.seed,a.mib,a.pair_dir,json.loads(a.steady.read_text()))
    a.output.write_text(json.dumps(r,indent=2)+'\n')
    for t in r['trials']:print(t['case'],t['level'],t['patch_bytes'],t['arf_guarded_payload_min'],t['oracle'])
if __name__=='__main__':main()
