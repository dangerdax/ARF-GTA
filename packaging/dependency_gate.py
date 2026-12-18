"""Verify the reviewed Python wheel manifest, lock files and selected wheelhouse.

Uses only the Python standard library so verification runs before installing
third-party dependencies. The checked-in manifest is a reviewed trust input,
not a dynamically trusted index response or a publisher signature.
"""
import argparse
import ast
from email.parser import BytesParser
import hashlib
import json
from pathlib import Path
import re
import tomllib
from urllib.parse import urlsplit
from zipfile import ZipFile

MANIFEST='packaging/dependency-lock.json'
LOCKS={'runtime':'requirements-release.lock','build':'requirements-build.lock'}
HEADER=('# Hash-pinned CPython 3.11-3.13 / glibc Linux x86_64 wheels.\n'
        '# Generated from packaging/dependency-lock.json; never edit hashes independently.\n')


def sha256(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def require(condition,message):
    if not condition:raise ValueError(message)


def read_manifest(root):
    doc=json.loads((root/MANIFEST).read_text())
    require(type(doc) is dict and set(doc)=={'schema','scope','packages'} and
            doc['schema']=='arf-python-dependency-lock/1' and type(doc['packages']) is list,
            'dependency manifest schema')
    names=set();files=set()
    for p in doc['packages']:
        require(type(p) is dict and set(p)=={'name','version','group','source','wheels'}, 'dependency fields')
        name,version=p['name'],p['version']
        require(isinstance(name,str) and re.fullmatch(r'[a-z0-9-]+',name) and name not in names
                and isinstance(version,str) and re.fullmatch(r'[0-9][0-9A-Za-z.]*',version)
                and p['group'] in LOCKS and p['source']==f'https://pypi.org/pypi/{name}/{version}/json'
                and type(p['wheels']) is list and bool(p['wheels']), 'dependency identity')
        names.add(name)
        for w in p['wheels']:
            require(type(w) is dict and set(w)=={'filename','sha256','size','url'}, 'wheel fields')
            fn=w['filename'];url=urlsplit(w['url'])
            require(isinstance(fn,str) and re.fullmatch(r'[A-Za-z0-9_.-]+\.whl',fn)
                    and fn.startswith(f'{name.replace("-","_")}-{version}-') and fn not in files
                    and ('-none-any.whl' in fn or ('manylinux' in fn and 'x86_64' in fn))
                    and isinstance(w['sha256'],str) and re.fullmatch(r'[a-f0-9]{64}',w['sha256'])
                    and type(w['size']) is int and 0<w['size']<=100*1024*1024
                    and url.scheme=='https' and url.netloc=='files.pythonhosted.org'
                    and url.path.startswith('/packages/') and url.path.endswith('/'+fn)
                    and not url.query and not url.fragment, 'wheel identity')
            files.add(fn)
    return doc


def render_lock(packages):
    lines=[HEADER.rstrip('\n')]
    for p in packages:
        hashes=sorted({w['sha256'] for w in p['wheels']})
        lines.append(p['name']+'=='+p['version']+' \\\n    '+' \\\n    '.join('--hash=sha256:'+h for h in hashes))
    return '\n'.join(lines)+'\n'


def check_locks(root,doc):
    packages=doc['packages']
    for group,filename in LOCKS.items():
        require((root/filename).read_text()==render_lock(p for p in packages if p['group']==group),
                f'lock drift: {filename}')
    require((root/'requirements-download.txt').read_text()==render_lock(p for p in packages if p['name']=='zstandard'),
            'lock drift: requirements-download.txt')
    require((root/'requirements-release.txt').read_text()=='# Qualified runtime lock (binary wheels + SHA-256).\n-r requirements-release.lock\n',
            'legacy runtime requirements must use hash lock')
    calls=[n for n in ast.walk(ast.parse((root/'setup.py').read_text())) if isinstance(n,ast.Call)
           and isinstance(n.func,ast.Name) and n.func.id=='setup']
    require(len(calls)==1,'setup declaration')
    kwargs={x.arg:x.value for x in calls[0].keywords}
    runtime={p['name']+'=='+p['version'] for p in packages if p['group']=='runtime'}
    expected=ast.literal_eval(kwargs['install_requires'])
    require(len(expected)==len(runtime) and set(expected)==runtime,'runtime metadata/lock drift')
    build=tomllib.loads((root/'pyproject.toml').read_text())['build-system']['requires']
    locked_build={p['name']+'=='+p['version'] for p in packages if p['group']=='build'}
    require(set(build)<=locked_build and {p.split('==')[0] for p in build}=={'setuptools','wheel'},
            'build metadata/lock drift')
    require({'pip','setuptools','wheel','packaging'}=={p['name'] for p in packages if p['group']=='build'},
            'incomplete build toolchain lock')
    return ast.literal_eval(kwargs['version'])


def verify_wheelhouse(doc,wheelhouse):
    approved={w['filename']:(p,w) for p in doc['packages'] for w in p['wheels']}
    selected={}
    for path in sorted(wheelhouse.iterdir()):
        require(path.is_file() and not path.is_symlink() and path.name in approved,
                f'unreviewed wheelhouse entry: {path.name}')
        p,w=approved[path.name]
        require(p['name'] not in selected, f'duplicate dependency selection: {p["name"]}')
        require(path.stat().st_size==w['size'] and sha256(path)==w['sha256'],
                f'wheel hash/size mismatch: {path.name}')
        with ZipFile(path) as z:
            names=[n for n in z.namelist() if n.count('/')==1 and n.endswith('.dist-info/METADATA')]
            require(len(names)==1,'wheel metadata shape')
            meta=BytesParser().parsebytes(z.read(names[0]))
        require(meta['Name'] and meta['Name'].lower().replace('_','-')==p['name'] and
                meta['Version']==p['version'],f'wheel metadata mismatch: {path.name}')
        selected[p['name']]=dict(name=p['name'],version=p['version'],group=p['group'],
                                  filename=path.name,sha256=w['sha256'],size=w['size'])
    require(set(selected)=={p['name'] for p in doc['packages']},'wheelhouse incomplete')
    return [selected[k] for k in sorted(selected)]


def evidence(root,wheelhouse):
    doc=read_manifest(root)
    version=check_locks(root,doc)
    return dict(schema='arf-dependency-evidence/1',version=version,
                manifest_sha256=sha256(root/MANIFEST),
                locks={name:sha256(root/name) for name in [*LOCKS.values(),'requirements-download.txt','requirements-release.txt']},
                selected=verify_wheelhouse(doc,wheelhouse))


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--wheelhouse',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    a=p.parse_args()
    report=evidence(a.root,a.wheelhouse)
    a.output.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(f"PASS {len(report['selected'])} reviewed binary wheels; lock files consistent")


if __name__=='__main__':main()
