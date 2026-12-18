"""Isolated disabled-cache path ablation, not a deployment throughput claim."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import statistics
import tempfile
import time
from fusion_release.cache import State
from fusion_release.chunks import BLOCK,sha

def run(mib=64,rounds=7,seed=73991):
    rng=random.Random(seed)
    data=[rng.randbytes(BLOCK) for _ in range(mib)]
    expected=[sha(b) for b in data]
    rows=[]
    with tempfile.TemporaryDirectory(prefix='arf-cache-ablation-') as p:
        state=State(Path(p)/'state',0)
        try:
            for trial in range(rounds):
                order=['v4-disabled-cache-work','v5-skip-disabled-cache-work']
                random.Random(seed+trial).shuffle(order)
                for mode in order:
                    start=time.perf_counter_ns();cpu=time.process_time_ns()
                    received=[]
                    for digest,b in zip(expected,data):
                        if mode=='v4-disabled-cache-work':
                            assert not state.has(digest,len(b))
                            assert state.get(digest,len(b)) is None
                        # Both branches keep the actual mandatory chunk digest check.
                        calculated=sha(b)
                        if calculated!=digest:raise AssertionError('digest mismatch')
                        if mode=='v4-disabled-cache-work':
                            state.put(digest,b) # redundant validation, not cached
                        received.append(calculated)
                    wall=time.perf_counter_ns()-start;cpuns=time.process_time_ns()-cpu
                    assert received==expected and not any(state.objects.iterdir())
                    rows.append({'trial':trial,'mode':mode,'cpu_ns':cpuns,'wall_ns':wall,'oracle':'PASS'})
        finally:state.close()
    med={m:{'cpu_ns':statistics.median(x['cpu_ns'] for x in rows if x['mode']==m),
            'wall_ns':statistics.median(x['wall_ns'] for x in rows if x['mode']==m)} for m in {x['mode'] for x in rows}}
    return {'boundary':'ALG_INPROCESS: representative missing-chunk cache operations + mandatory chunk hash only; no socket, decode, file write or final SHA; not full transfer',
            'seed':seed,'mib':mib,'rounds':rounds,'fixture_inventory_sha256':hashlib.sha256(b''.join(bytes.fromhex(d) for d in expected)).hexdigest(),
            'summary':med,'cpu_ratio':med['v5-skip-disabled-cache-work']['cpu_ns']/med['v4-disabled-cache-work']['cpu_ns'],'trials':rows}
def main():
    p=argparse.ArgumentParser();p.add_argument('--mib',type=int,default=64);p.add_argument('--rounds',type=int,default=7);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if not 1<=a.mib<=128 or not 1<=a.rounds<=31:p.error('bounded workload')
    a.output.write_text(json.dumps(run(a.mib,a.rounds),indent=2)+'\n')
if __name__=='__main__':main()
