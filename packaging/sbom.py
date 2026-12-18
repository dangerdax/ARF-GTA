"""Generate a scoped CycloneDX inventory of the wheel and pinned Python runtime deps.

This is an engineering SBOM, not a full machine/container/transitive native
binary inventory. The cryptography wheel's bundled native components must
also be covered by independent vulnerability/configuration scanning.
"""
import argparse
from datetime import datetime,timezone
import hashlib
import importlib.metadata as md
import json
from pathlib import Path
import platform
import uuid
from zipfile import ZipFile
from email.parser import BytesParser

def component(name):
    d=md.distribution(name);m=d.metadata;v=d.version
    c={'type':'library','bom-ref':f'pkg:pypi/{name}@{v}','name':name,'version':v,'purl':f'pkg:pypi/{name}@{v}'}
    if m.get('License-Expression'):c['licenses']=[{'expression':m['License-Expression']}]
    return c

def main():
    p=argparse.ArgumentParser();p.add_argument('--wheel',required=True,type=Path);p.add_argument('--output',required=True,type=Path);p.add_argument('--build-evidence',type=Path);a=p.parse_args()
    from cryptography.hazmat.backends.openssl.backend import backend
    import zstandard
    with ZipFile(a.wheel) as z:
        metadata=next(n for n in z.namelist() if n.endswith('.dist-info/METADATA'))
        version=BytesParser().parsebytes(z.read(metadata))['Version']
    deps=[component(n) for n in ('cryptography','cffi','pycparser','zstandard')]
    if a.build_evidence:
        evidence=json.loads(a.build_evidence.read_text())
        wheel_digest=hashlib.sha256(a.wheel.read_bytes()).hexdigest()
        if evidence['wheel']['sha256']!=wheel_digest:raise ValueError('SBOM wheel/evidence mismatch')
        selected={p['name']:p for p in evidence['dependencies']['selected'] if p['group']=='runtime'}
        if set(selected)!={d['name'] for d in deps}:raise ValueError('SBOM runtime scope mismatch')
        for d in deps:
            p=selected[d['name']]
            if p['version']!=d['version']:raise ValueError('SBOM installed version mismatch')
            d['hashes']=[{'alg':'SHA-256','content':p['sha256']}]
            d['properties']=[{'name':'arf:hash-scope','value':'reviewed input wheel, not individual installed files'},
                             {'name':'arf:wheel-filename','value':p['filename']}]
    ref='pkg:pypi/arf-gta-fusion@'+version
    product={'type':'application','bom-ref':ref,'name':'arf-gta-fusion','version':version,'purl':ref,'hashes':[{'alg':'SHA-256','content':hashlib.sha256(a.wheel.read_bytes()).hexdigest()}]}
    doc={'bomFormat':'CycloneDX','specVersion':'1.6','serialNumber':'urn:uuid:'+str(uuid.uuid4()),'version':1,
         'metadata':{'timestamp':datetime.now(timezone.utc).isoformat(),'component':product,'properties':[
             {'name':'arf:scope','value':'engineering wheel + installed pinned Python runtime dependencies only; not complete binary inventory'},
             {'name':'arf:python','value':platform.python_version()},
             {'name':'arf:platform','value':platform.platform()},
             {'name':'arf:cryptography-openssl','value':backend.openssl_version_text()},
             {'name':'arf:zstd-native','value':'.'.join(map(str,zstandard.ZSTD_VERSION))}]},
         'components':deps,'dependencies':[{'ref':ref,'dependsOn':[x['bom-ref'] for x in deps]},
             {'ref':deps[0]['bom-ref'],'dependsOn':[deps[1]['bom-ref']]},{'ref':deps[1]['bom-ref'],'dependsOn':[deps[2]['bom-ref']]},
             {'ref':deps[2]['bom-ref'],'dependsOn':[]},{'ref':deps[3]['bom-ref'],'dependsOn':[]}]}
    a.output.write_text(json.dumps(doc,indent=2)+'\n')
    print('Scoped CycloneDX SBOM written:',a.output)
if __name__=='__main__':main()
