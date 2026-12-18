"""Controlled loopback recovery drill, 60s before/after; no external targets."""
import concurrent.futures
import json
import math
from pathlib import Path
import statistics
import sys
import tempfile
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from fusion_release.chunks import build
from fusion_release.security_state import SecurityState,read_export
from fusion_release.state_recovery import verified_state_copy
from fusion_release.witness import check_lineage
from test_witness_origin import WitnessFixture

def phase(f,expected):
    started=time.monotonic();deadline=started+60
    def worker(n):
        rows=[];i=0
        while time.monotonic()<deadline:
            valid=(n+i)%2==0;t=time.monotonic()
            try:
                actual=f.request(token=f.token if valid else '0'*64)
                ok=actual==((200,expected) if valid else (401,b''))
                status=actual[0]
            except Exception as exc:ok=False;status=type(exc).__name__
            rows.append((valid,ok,status,(time.monotonic()-t)*1000));i+=1
        return rows
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        rows=[r for group in pool.map(worker,range(8)) for r in group]
    elapsed=time.monotonic()-started;times=sorted(r[3] for r in rows)
    result=dict(seconds=elapsed,requests=len(rows),valid_exact=sum(r[0] and r[1] for r in rows),
        denied=sum(not r[0] and r[1] for r in rows),failed=sum(not r[1] for r in rows),
        requests_per_second=len(rows)/elapsed,median_ms=statistics.median(times),
        p95_ms=times[math.ceil(len(times)*.95)-1],p99_ms=times[math.ceil(len(times)*.99)-1],
        audit=f.server.audit_stats(),witness_budget=check_lineage(read_export(f.state),f.body()))
    print(json.dumps(result),flush=True)
    assert result['failed']==0
    return result

def main():
    build()
    with tempfile.TemporaryDirectory() as d:
        f=WitnessFixture(d,capacity=2048);expected=f.src.read_bytes()
        s=SecurityState(f.state,2048)
        with s.db:
            for _ in range(2047):s._append('PEER_DENIED',1)
        s.close();f.approve()
        def copy(source,target,restore=False):
            return verified_state_copy(source,target,f.acl,f.approval,f.witness_pub,
                'witness-lab',restore=restore,offline=True)
        stale=f.d/'stale.sqlite';copy(f.state,stale)
        f.start()
        try:
            assert f.request()==(200,expected)
            before=phase(f,expected)
            recovery_start=time.monotonic();f.stop()
            f.approve()
            backup=f.d/'verified-backup.sqlite';backup_result=copy(f.state,backup)
            try:copy(stale,f.d/'rejected.sqlite',True)
            except ValueError:stale_rejected=True
            else:raise AssertionError('stale backup accepted')
            original=read_export(f.state)
            quarantine=f.d/'quarantine.sqlite'
            for suffix in ('','-wal','-shm','-journal'):
                path=Path(str(f.state)+suffix)
                if path.exists():path.rename(Path(str(quarantine)+suffix))
            restore_result=copy(backup,f.state,True)
            assert read_export(f.state)==original
            f.start();assert f.request()==(200,expected)
            recovery_seconds=time.monotonic()-recovery_start
            after=phase(f,expected)
            assert f.request()==(200,expected)
            result=dict(scope='local loopback; eight clients; controlled stopped-service recovery',
                artifact_bytes=len(expected),journal_capacity=2048,before=before,after=after,
                stale_backup_rejected=stale_rejected,recovery_seconds=recovery_seconds,
                exact_state_roundtrip=True,backup=backup_result,restore=restore_result,
                preserved_original=quarantine.exists())
            Path(sys.argv[1]).write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
        finally:f.stop()
if __name__=='__main__':main()
