"""Compare the research fusion protocol with conventional baselines on real local release pairs.

Produces distinct DEPLOY_MULTIPROCESS_TCP_LOOPBACK evidence, NOT signed
HTTPS release-layer evidence. Both artifacts are operator-provided.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
from .bench import run_case
from .chunker import build
from .protocol import MAX_ARTIFACT

def main():
    p=argparse.ArgumentParser();p.add_argument('--previous',required=True,type=Path);p.add_argument('--current',required=True,type=Path)
    p.add_argument('--case',default='real_release_update');p.add_argument('--rounds',type=int,default=5)
    p.add_argument('--seed',type=int,default=921);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
    if not 1<=a.rounds<=30:p.error('rounds bound')
    files=[a.previous,a.current]
    if any(not 0<f.stat().st_size<=MAX_ARTIFACT for f in files):p.error('artifact size bound')
    old,new=(f.read_bytes() for f in files)
    build()
    report={'boundary':'DEPLOY_MULTIPROCESS_TCP_LOOPBACK research harness; shared-key HMAC, framed TCP; NOT release HTTPS / Ed25519',
        'platform':platform.platform(),'python':platform.python_version(),'seed':a.seed,'rounds':a.rounds,
        'workload_provenance':[{'name':f.name,'size':len(b),'sha256':hashlib.sha256(b).hexdigest()} for f,b in zip(files,(old,new))],
        'notes':'Local actual source-release artifacts; exact independent byte and frame counters. All modes use same research authentication. Policy prior 100 Mbps, no physical network shaping. Raw paired trials and publication/cache costs preserved.',
        'rows':[run_case(a.case,new,old,None,a.rounds,a.seed,100)]}
    a.output.write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
