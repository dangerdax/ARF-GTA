"""Matched local security-verification and TLS transfer benchmark, not WAN qualification.

Run the SAME script from each checked-out source tree:
  PYTHONPATH=.:tests python /path/to/benchmark_streaming_witness.py --label a20
  PYTHONPATH=.:tests python /path/to/benchmark_streaming_witness.py --label a21
Use identical Python/SQLite/compiler/host, sequentially without other tests.
"""
import argparse
import json
import platform
import sqlite3
import statistics
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fusion_release.chunks import build
from fusion_release.security_state import SecurityState, read_export
from fusion_release.witness import issue_approval, verify_approval


def policy_cost(n):
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'state.sqlite'
        s=SecurityState(p,n)
        s.accept_policy(1,'a'*64)
        with s.db:
            for _ in range(n-1):s._append('AUTH_DENIED',1)
        s.close()
        export=read_export(p)
        assert len(export['journal']['events'])==n
        key=Ed25519PrivateKey.generate()
        approval=issue_approval(export,export['policy'],key,'bench')
        body=verify_approval(approval,key.public_key(),'bench')
        del export
        s=SecurityState(p,n,witness=body)
        try:
            s.accept_policy(1,'a'*64)
            samples=[]
            for _ in range(5):
                t=time.perf_counter_ns()
                s.accept_policy(1,'a'*64)
                samples.append((time.perf_counter_ns()-t)/1e6)
        finally:s.close()
        return dict(retained=n,samples_ms=samples,median_ms=statistics.median(samples))


def tls_cost(n,requests=48,workers=4):
    from test_witness_origin import WitnessFixture
    with tempfile.TemporaryDirectory() as d:
        f=WitnessFixture(d,capacity=n)
        s=SecurityState(f.state,n)
        with s.db:
            for _ in range(n-1):s._append('PEER_DENIED',1)
        s.close()
        f.approve()
        assert len(read_export(f.state)['journal']['events'])==n
        f.start()
        try:
            expected=f.src.read_bytes()
            assert f.request()==(200,expected) # warmup and exact control
            wrong='0'*64
            def request(i):
                legitimate=i%2==0
                t=time.perf_counter_ns()
                actual=f.request(token=f.token if legitimate else wrong)
                elapsed=(time.perf_counter_ns()-t)/1e6
                assert actual==((200,expected) if legitimate else (401,b'')), (i,actual[0])
                return dict(legitimate=legitimate,ms=elapsed)
            t=time.perf_counter_ns()
            with ThreadPoolExecutor(max_workers=workers) as pool: results=list(pool.map(request,range(requests)))
            elapsed=(time.perf_counter_ns()-t)/1e9
            assert f.request()==(200,expected)
            samples=sorted(r['ms'] for r in results)
            return dict(retained=n,workers=workers,requests=requests,
                        exact=sum(r['legitimate'] for r in results),
                        denied=sum(not r['legitimate'] for r in results),
                        elapsed_seconds=elapsed,requests_per_second=requests/elapsed,
                        median_ms=statistics.median(samples),
                        max_ms=max(samples),samples=results)
        finally:f.stop()


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--label',required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    build()
    out=dict(label=a.label,python=platform.python_version(),sqlite=sqlite3.sqlite_version,
             policy=[],loopback_tls=[])
    for n in (16,128,2048,8192,65536):
        row=policy_cost(n);out['policy'].append(row)
        print(a.label,'policy',n,round(row['median_ms'],3),flush=True)
    for n in (2048,8192):
        row=tls_cost(n);out['loopback_tls'].append(row)
        print(a.label,'TLS',n,round(row['requests_per_second'],2),row['exact'],row['denied'],flush=True)
    a.output.write_text(json.dumps(out,sort_keys=True,indent=2)+'\n')


if __name__=='__main__':main()
