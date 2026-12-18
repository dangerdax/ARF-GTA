"""Build twice in clean directories; fail closed if bytes or evidence differ.

The evidence is an unsigned, locally verifiable build record. It deliberately
does not claim an independent signed builder identity or hermetic OS inputs.
"""
import argparse
from email.parser import BytesParser
import importlib.metadata as md
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from check_wheel import check
from dependency_gate import evidence, require, sha256

BUILD_ENV={'SOURCE_DATE_EPOCH':'1797540000','CC':'gcc','LDSHARED':'gcc -shared',
           'CFLAGS':'-g0','PYTHONHASHSEED':'0'}
RECORD='build-evidence.json'
WHEEL_LOCK='release-wheel.lock'


def source_paths(root):
    files=[root/'setup.py',root/'pyproject.toml',root/'evaluation/download_fusion/gear.c']
    for path in sorted((root/'fusion_release').iterdir()):
        if path.name=='__pycache__' and path.is_dir() and not path.is_symlink():continue
        require(path.is_file() and not path.is_symlink() and path.suffix=='.py',
                f'unreviewed build input: {path.name}')
        files.append(path)
    require(all(p.is_file() and not p.is_symlink() for p in files),'missing or unsafe build input')
    return sorted(files)


def source_hashes(root):
    return {p.relative_to(root).as_posix():sha256(p) for p in source_paths(root)}


def recipe_hashes(root):
    return {name:sha256(root/name) for name in ('packaging/dependency_gate.py',
                  'packaging/reproducible_build.py','packaging/check_wheel.py')}


def verify_toolchain(report):
    for p in report['selected']:
        require(md.version(p['name'])==p['version'],f'installed version mismatch: {p["name"]}')


def wheel_identity(path):
    with ZipFile(path) as z:
        names=[n for n in z.namelist() if n.count('/')==1 and n.endswith('.dist-info/METADATA')]
        require(len(names)==1,'release wheel metadata')
        meta=BytesParser().parsebytes(z.read(names[0]))
    require(meta['Name']=='arf-gta-fusion' and re.fullmatch(r'0\.1\.0a[0-9]+',meta['Version'] or ''),
            'unexpected release wheel identity')
    return meta['Version']


def wheel_lock(path):
    return f'arf-gta-fusion=={wheel_identity(path)} --hash=sha256:{sha256(path)}\n'


def build(root,destination):
    src=destination/'src';dist=destination/'dist'
    for p in source_paths(root):
        target=src/p.relative_to(root)
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,target)
    dist.mkdir()
    env=os.environ.copy()
    for name in ('CPPFLAGS','LDFLAGS','CXXFLAGS','CXX','AR'):env.pop(name,None)
    env.update(BUILD_ENV)
    subprocess.run([sys.executable,'-m','pip','--isolated','wheel','--no-index',
                    '--no-deps','--no-build-isolation','--wheel-dir',str(dist),'.'],
                   cwd=src,env=env,check=True)
    wheels=list(dist.glob('*.whl'))
    require(len(wheels)==1,'expected one built wheel')
    check(wheels[0])
    return wheels[0]


def compare_builds(first,second):
    require(first.name==second.name and first.stat().st_size==second.stat().st_size and
            sha256(first)==sha256(second),'clean wheel builds are not byte-identical')
    return sha256(first)


def verify(root,wheelhouse,out,source_ref=None):
    report=json.loads((out/RECORD).read_text())
    require(report['schema']=='arf-build-evidence/1','build evidence schema')
    if source_ref is not None:require(report['source_ref']==source_ref,'build source reference mismatch')
    require(report['dependencies']==evidence(root,wheelhouse),'dependency evidence mismatch')
    require(report['source_sha256']==source_hashes(root),'build source mismatch')
    require(report['build_recipe_sha256']==recipe_hashes(root),'build recipe mismatch')
    require(report['build_environment']==BUILD_ENV,'build environment mismatch')
    wheels=list(out.glob('*.whl'))
    require(len(wheels)==1,'expected one output wheel')
    w=wheels[0];d=sha256(w)
    require(report['wheel']==dict(filename=w.name,sha256=d,size=w.stat().st_size)
            and report['clean_build_sha256']==[d,d], 'build evidence wheel mismatch')
    require(report['dependencies']['version']==wheel_identity(w),'wheel version/lock mismatch')
    require((out/WHEEL_LOCK).read_text()==wheel_lock(w),'release wheel lock mismatch')
    check(w)
    print('PASS build evidence, source digests, chosen wheel hashes and output wheel')
    return report


def reproduce(root,wheelhouse,out,source_ref):
    deps=evidence(root,wheelhouse)
    verify_toolchain(deps)
    source=source_hashes(root);recipe=recipe_hashes(root)
    out.mkdir(parents=True,exist_ok=True)
    require(not any(out.iterdir()),'output directory must be empty')
    with tempfile.TemporaryDirectory(prefix='arf-build-a-') as a, tempfile.TemporaryDirectory(prefix='arf-build-b-') as b:
        first=build(root,Path(a));second=build(root,Path(b))
        digest=compare_builds(first,second)
        require(source==source_hashes(root) and recipe==recipe_hashes(root),'source or build recipe changed during the build')
        require(deps['version']==wheel_identity(first),'built wheel version mismatch')
        wheel=out/first.name
        shutil.copyfile(first,wheel)
    (out/WHEEL_LOCK).write_text(wheel_lock(wheel))
    report=dict(schema='arf-build-evidence/1',source_ref=source_ref,source_sha256=source,build_recipe_sha256=recipe,
                dependencies=deps,build_environment=BUILD_ENV,
                toolchain=dict(python=platform.python_version(),implementation=platform.python_implementation(),
                               platform=platform.platform(),compiler=subprocess.check_output(['gcc','--version'],text=True).splitlines()[0],
                               pip=md.version('pip'),setuptools=md.version('setuptools'),wheel=md.version('wheel'),packaging=md.version('packaging')),
                wheel=dict(filename=wheel.name,sha256=digest,size=wheel.stat().st_size),
                clean_build_sha256=[digest,digest],
                scope='same-host reproducibility; unsigned evidence; runner, OS and compiler not independently pinned')
    (out/RECORD).write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    return verify(root,wheelhouse,out,source_ref)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--wheelhouse',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--source-ref')
    p.add_argument('--verify-only',action='store_true')
    a=p.parse_args()
    if a.verify_only:verify(a.root.resolve(),a.wheelhouse.resolve(),a.output.resolve(),a.source_ref)
    else:reproduce(a.root.resolve(),a.wheelhouse.resolve(),a.output.resolve(),a.source_ref or 'local-unidentified-source')


if __name__=='__main__':main()
