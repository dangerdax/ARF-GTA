"""Compare same-host clean wheel builds; not cross-platform or supply-chain attestation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile
ROOT=Path(__file__).resolve().parents[2]

def build(root,work,extra):
    work.mkdir()
    for rel in ('setup.py','pyproject.toml','evaluation/download_fusion/gear.c'):
        p=work/rel;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(root/rel,p)
    (work/'fusion_release').mkdir()
    for p in (root/'fusion_release').glob('*.py'):shutil.copyfile(p,work/'fusion_release'/p.name)
    out=work/'wheels';out.mkdir()
    env=dict(os.environ,SOURCE_DATE_EPOCH='1797540000',CC='gcc',LDSHARED='gcc -shared')
    env.pop('CFLAGS',None)
    if extra:env['CFLAGS']='-g0'
    r=subprocess.run([sys.executable,'-m','pip','wheel','--no-deps','--no-build-isolation','--wheel-dir',str(out),'.'],cwd=work,env=env,capture_output=True,text=True,check=True)
    wheel=next(out.glob('*.whl'))
    subprocess.run([sys.executable,str(root/'packaging/check_wheel.py'),str(wheel)],check=True)
    return wheel

def compare(a,b):
    def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
    with zipfile.ZipFile(a) as x,zipfile.ZipFile(b) as y:
        names=set(x.namelist());assert names==set(y.namelist())
        diff=sorted(n for n in names if x.read(n)!=y.read(n))
    return dict(sha256=[sha(a),sha(b)],byte_identical=a.read_bytes()==b.read_bytes(),different_members=diff)

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',required=True,type=Path);a=p.parse_args()
    result=dict(boundary='Same host, same installed compiler/build dependencies, separate clean source copies, fixed SOURCE_DATE_EPOCH. No independent builder or dependency hash lock.',
                python=sys.version.split()[0],gcc=subprocess.check_output(['gcc','-dumpfullversion'],text=True).strip(),modes={})
    with tempfile.TemporaryDirectory() as t:
        for mode,extra in [('default',False),('no-debug',True)]:
            x=build(ROOT,Path(t)/(mode+'-first'),extra);y=build(ROOT,Path(t)/(mode+'-second'),extra)
            result['modes'][mode]=compare(x,y);print(mode,result['modes'][mode],flush=True)
    a.output.write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
