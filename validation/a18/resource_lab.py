"""Bounded actual loopback TLS lifecycle experiment; only ephemeral local sockets."""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_resource_guard import GuardedFixture,wait_for
from fusion_release.resource_guard import GuardConfig
from fusion_release.chunks import build

def active(f):
    # Test-only inspection of the existing fixed worker semaphore in both arms.
    sem=f.server.semaphore
    with sem._cond:return 4-sem._value

def measure_wait(f,start,target=0):
    assert wait_for(lambda:active(f)==target,5),'worker slots did not recover'
    return time.monotonic()-start

def exact(f,number):
    status,body=f.request();assert status==200
    output=f.d/f'control-{number}';output.write_bytes(body)
    subprocess.run(['cmp','-s',str(f.src),str(output)],check=True)
    return len(body)

def run_arm(d,source,guarded):
    f=GuardedFixture(d,source);rows=[]
    try:
        f.start(guarded=guarded,config=GuardConfig(max_pending=2,handshake_seconds=.5,header_seconds=.5,response_seconds=4))
        for trial in range(2):
            controls=[exact(f,trial*3)]
            assert wait_for(lambda:active(f)==0)
            start=time.monotonic();raw=[f.raw(),f.raw()]
            try:
                assert wait_for(lambda:active(f)==2)
                handshake_recovery=measure_wait(f,start)
            finally:
                for s in raw:s.close()
            controls.append(exact(f,trial*3+1));assert wait_for(lambda:active(f)==0)
            start=time.monotonic();socks=[f.tls(),f.tls()]
            try:
                for s in socks:s.sendall(f.head()+b'X-Drip: ')
                assert wait_for(lambda:active(f)==2)
                first_recovered=None
                sends=0
                # Finite 1.2-second progress at 120 ms intervals, shorter than
                # unguarded 2-second inactivity timeout.
                for _ in range(10):
                    time.sleep(.12)
                    for s in socks:
                        try:s.sendall(b'x');sends+=1
                        except OSError:pass
                    if first_recovered is None and active(f)==0:first_recovered=time.monotonic()-start
                still_occupied=active(f)
                recovered=first_recovered if first_recovered is not None else measure_wait(f,start)
                assert (still_occupied==0) if guarded else (still_occupied==2)
            finally:
                for s in socks:s.close()
            controls.append(exact(f,trial*3+2));assert wait_for(lambda:active(f)==0)
            status,body=f.request(token='0'*64);assert status==401 and body==b''
            assert wait_for(lambda:active(f)==0)
            rows.append(dict(trial=trial,exact_control_bytes=controls,denied_status=status,denied_bytes=len(body),
                stalled_handshake_sockets=2,stalled_header_sockets=2,handshake_recovery_seconds=handshake_recovery,
                header_recovery_seconds=recovered,occupied_after_drip=still_occupied,successful_client_drip_sends=sends))
        stats=f.server.resource_stats()
        if guarded:
            assert stats['handshake_deadlines']==4 and stats['header_deadlines']==4 and stats['active']==stats['pending']==0
            assert stats['max_pending']<=2 and stats['max_active']<=4 and stats['accepted']==stats['finished']
        return dict(arm='guarded' if guarded else 'unguarded',sha256=hashlib.sha256(f.src.read_bytes()).hexdigest(),
            artifact_bytes=f.src.stat().st_size,rows=rows,stats=stats)
    finally:f.stop()

def main():
    p=argparse.ArgumentParser();p.add_argument('--historical',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args();build()
    result=dict(boundary='Actual local TLS sockets, two stalls per phase, fixed 4 worker cap, absolute 0.5s guard vs existing 2s inactivity timeout. Deliberately bounded fixture, no WAN or real attack/load.',cases=[])
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        for i,(name,src) in enumerate((('synthetic-256KiB',None),('historical-ARF-zip',a.historical))):
            arms=[]
            for guarded in ((False,True) if i==0 else (True,False)):
                data=run_arm(root/f'{i}-{guarded}',src,guarded);arms.append(data)
                print(name,data['arm'],[(round(r['handshake_recovery_seconds'],3),round(r['header_recovery_seconds'],3),r['occupied_after_drip']) for r in data['rows']],flush=True)
            assert arms[0]['sha256']==arms[1]['sha256']
            result['cases'].append(dict(case=name,arms=arms))
    rows=[r for c in result['cases'] for a in c['arms'] for r in a['rows']]
    result['summary']=dict(rounds=len(rows),exact_controls=sum(len(r['exact_control_bytes']) for r in rows),
        denied_controls=len(rows),stalled_sockets=sum(r['stalled_header_sockets']+r['stalled_handshake_sockets'] for r in rows),
        guarded_complete_recovery=sum(r['occupied_after_drip']==0 for r in rows),
        unguarded_still_occupied=sum(r['occupied_after_drip']==2 for r in rows))
    print(json.dumps(result['summary']),flush=True)
    a.output.write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
