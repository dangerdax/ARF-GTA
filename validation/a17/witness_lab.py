"""Bounded loopback TLS-only experiments; no external traffic or attack tooling."""
import argparse
import hashlib
import json
import random
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
from test_witness_origin import WitnessFixture
from fusion_release.access import new_token
from fusion_release.security_state import read_export
from fusion_release.witness import check_lineage
from fusion_release.chunks import build

def arm(d,source,witnessed):
    f=WitnessFixture(d,source,capacity=64)
    bad=new_token();n=200;probes=10;rows=[]
    def fetch(label,seq):
        t=time.perf_counter_ns()
        status,body=f.request(token=bad if label=='denied' else None)
        if label=='denied':assert status==401 and body==b''
        else:
            assert status==200
            # Independent bytewise comparison for concurrent controls.
            assert body==f.src.read_bytes()
        return dict(kind=label,sequence=seq,status=status,bytes=len(body),elapsed_ns=time.perf_counter_ns()-t)
    try:
        f.start(witnessed=witnessed)
        status,body=f.request();assert status==200
        output=f.d/'before';output.write_bytes(body);subprocess.run(['cmp','-s',str(f.src),str(output)],check=True)
        schedule=[('denied',i) for i in range(n)]+[('control',i) for i in range(probes)]
        random.Random(177002).shuffle(schedule)
        t=time.perf_counter_ns();cpu=time.process_time_ns()
        with ThreadPoolExecutor(max_workers=8) as pool:
            rows=list(pool.map(lambda a:fetch(*a),schedule))
        elapsed=time.perf_counter_ns()-t;cpu=time.process_time_ns()-cpu
        assert f.request()==(200,f.src.read_bytes())
        stats=f.server.audit_stats();assert stats['observed']==n and stats['storage_failures']==0
        assert stats['observed']==stats['persisted']+stats['suppressed']
        f.stop();e=read_export(f.state)
        remaining=None
        try:remaining=check_lineage(e,f.body());floor=True
        except ValueError:floor=False
        if witnessed:
            assert floor and stats['suppressed']>0 and stats['persisted']<n
        else:assert not floor and stats['persisted']==n
        f.start(witnessed=witnessed)
        status,body=f.request();assert status==200
        output=f.d/'after';output.write_bytes(body);subprocess.run(['cmp','-s',str(f.src),str(output)],check=True)
        return dict(arm='witnessed' if witnessed else 'local-only',artifact_sha256=hashlib.sha256(f.src.read_bytes()).hexdigest(),
            artifact_bytes=f.src.stat().st_size,denials=n,concurrent_controls=probes,serial_controls=3,stats=stats,
            witness_floor_verifiable=floor,remaining_events=remaining,retained=len(e['journal']['events']),head=e['journal']['head'],
            restarted=True,elapsed_ns=elapsed,combined_process_cpu_ns=cpu,requests=rows,
            export=e,approval=f.approval.read_text(),witness_public_pem=f.witness_pub.read_text(),origin_id='witness-lab')
    finally:f.stop()
def main():
    p=argparse.ArgumentParser();p.add_argument('--historical',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args();build()
    out=dict(boundary='Actual loopback TLS, bounded authorized fixture, eight workers, single process CPU includes server and clients; not WAN or internet DDoS',cases=[])
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        for i,(label,source) in enumerate((('synthetic-256KiB',None),('historical-ARF-zip',a.historical))):
            arms=[]
            for w in ((False,True) if i==0 else (True,False)):
                result=arm(d/f'{i}-{w}',source,w);arms.append(result)
                print(label,result['arm'],result['stats'],result['witness_floor_verifiable'],flush=True)
            assert arms[0]['artifact_sha256']==arms[1]['artifact_sha256']
            out['cases'].append(dict(case=label,arms=arms))
        all_arms=[v for c in out['cases'] for v in c['arms']]
        out['summary']=dict(denials=sum(x['denials'] for x in all_arms),exact_controls=sum(x['concurrent_controls']+x['serial_controls'] for x in all_arms),
            completed_restarts=sum(x['restarted'] for x in all_arms),witnessed_writes=sum(x['stats']['persisted'] for x in all_arms if x['arm']=='witnessed'),
            local_only_writes=sum(x['stats']['persisted'] for x in all_arms if x['arm']=='local-only'),witnessed_suppressed=sum(x['stats']['suppressed'] for x in all_arms if x['arm']=='witnessed'))
        print(json.dumps(out['summary']),flush=True)
    a.output.write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':main()
