"""Stage only reviewed, hash-verified Linux CPython 3.12 inputs for pilot image.

No signing keys, ACLs, data, repository checkout or build wheelhouse in context.
The pinned base manifest and scanner asset are reviewed inputs, not signatures.
"""
import argparse
import json
from pathlib import Path
import re
import shutil
from dependency_gate import require,sha256
from reproducible_build import verify

def image_lock(root):
    doc=json.loads((root/'packaging/container-input-lock.json').read_text())
    require(set(doc)=={'schema','platform','base','scanner'} and doc['schema']=='arf-container-input-lock/1'
            and doc['platform']=='linux/amd64','container lock schema')
    base=doc['base'];scan=doc['scanner']
    require(set(base)=={'repository','observed_tag','index_digest','manifest_digest'}
            and base['repository']=='docker.io/library/python' and base['observed_tag']=='3.12-slim'
            and all(re.fullmatch(r'sha256:[0-9a-f]{64}',base[k]) for k in ('index_digest','manifest_digest')),
            'container base identity')
    require(set(scan)=={'repository','tag','asset','sha256'} and scan['repository']=='aquasecurity/trivy'
            and re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+',scan['tag'])
            and scan['asset']==f"trivy_{scan['tag'][1:]}_Linux-64bit.tar.gz"
            and re.fullmatch(r'[a-f0-9]{64}',scan['sha256']), 'scanner identity')
    dockerfile=(root/'packaging/Dockerfile.pilot').read_text()
    expected=base['repository']+'@'+base['manifest_digest']
    require(re.findall(r'^FROM\s+(\S+)',dockerfile,re.M)==[expected,expected],'Dockerfile base lock drift')
    return doc

def stage(root,wheelhouse,release,output):
    lock=image_lock(root)
    report=verify(root,wheelhouse,release)
    require(report['toolchain']['python'].startswith('3.12.'),'container requires CPython 3.12 wheel')
    require(output.parent.is_dir() and not output.exists() and not output.is_symlink(),'context must be new')
    output.mkdir(mode=0o700)
    try:
        (output/'wheels').mkdir()
        sources={output/'Dockerfile':root/'packaging/Dockerfile.pilot',
                 output/'pilot-container.sh':root/'packaging/pilot-container.sh',
                 output/'requirements-release.lock':root/'requirements-release.lock',
                 output/'release-wheel.lock':release/'release-wheel.lock'}
        for p in report['dependencies']['selected']:
            if p['group']=='runtime':
                sources[output/'wheels'/p['filename']]=wheelhouse/p['filename']
                require(sha256(wheelhouse/p['filename'])==p['sha256'],'runtime wheel changed')
        wheel=report['wheel'];sources[output/'wheels'/wheel['filename']]=release/wheel['filename']
        require(sha256(release/wheel['filename'])==wheel['sha256'],'release wheel changed')
        hashes={}
        for dest,src in sources.items():
            require(src.is_file() and not src.is_symlink(),'unsafe context source')
            expected=sha256(src);shutil.copyfile(src,dest)
            require(sha256(dest)==expected,'context copy mismatch')
            hashes[dest.relative_to(output).as_posix()]=expected
        return dict(schema='arf-pilot-context/1',source_ref=report['source_ref'],platform=lock['platform'],
                    base=lock['base'],scanner=lock['scanner'],files=hashes)
    except BaseException:
        shutil.rmtree(output);raise

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--wheelhouse',type=Path,required=True)
    p.add_argument('--release',type=Path,required=True)
    p.add_argument('--context',type=Path,required=True)
    p.add_argument('--evidence',type=Path,required=True)
    args=p.parse_args()
    result=stage(args.root,args.wheelhouse,args.release,args.context)
    args.evidence.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(f"PASS exact pilot context: {len(result['files'])} files, no credentials or source checkout")
if __name__=='__main__':main()
