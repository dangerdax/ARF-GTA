"""Concurrent TCP consumers -> bounded broker -> independent verified source.

Each scenario runs a cold cohort, warm cohort, committed append, then two
cohorts against new epoch. Independently verify every delivered response.
CPU measured once for the broker+consumer process per wave, plus measured
source handler CPU; no double-counting process CPU across consumer threads.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
from pathlib import Path
import platform
import random
import sys
import tempfile
import threading
import time
from .benchmark import WORKLOADS,fixtures,percentile
from .harness import Worker
from .live_broker import Broker
from .wire import request
from .oracle import expected,verify,require

ARMS={"arf_union":("shared_arf",False),"arf_delta":("shared_arf",True),
      "conventional_projected_union":("shared_projected",False),"conventional_projected_delta":("shared_projected",True),
      "conventional_raw_delta":("shared_raw",True)}
PHASES=("cold","warm","post_append","post_append_warm")

def renamed(scope,rows,ids,n):
    new=f"cell-n{n:02d}-"+scope[5:]
    replace=lambda k:new+k[len(scope):]
    return new,[dict(r,scope=new,id=replace(r["id"])) for r in rows],[replace(k) for k in ids]

def demand_ids(rows,ids,n,seed,workload):
    rng=random.Random(seed);keys=[r["id"] for r in rows]
    allowed=set(keys)
    if workload=="full_retrieval":return [keys]*n
    cardinality=len([i for i in ids if i in allowed])
    return [sorted(rng.sample(keys,cardinality)) for _ in range(n)]

def run_case(nodes,workload,seed,levels,window_ms):
    rng=random.Random(seed);reports=[];ingests=[];timing={a:[] for a in ARMS}
    with tempfile.TemporaryDirectory() as t, ExitStack() as stack:
        p=Path(t);workers={a:stack.enter_context(Worker(b,p/(a+".db"),p/(a+".log"))) for a,(b,_) in ARMS.items()}
        brokers={a:stack.enter_context(Broker(workers[a],cache=c,window_ms=window_ms)) for a,(_,c) in ARMS.items()}
        pool=stack.enter_context(ThreadPoolExecutor(max_workers=max(levels)))
        require(len({w.proc.pid for w in workers.values()})==len(ARMS),"independence")
        scenarios=[renamed(s,rows,ids,n)+(n,) for s,rows,ids in fixtures(nodes,workload,seed) for n in levels]
        rng.shuffle(scenarios)
        for scope,rows,ids,n in scenarios:
            split=max(1,len(rows)-max(1,len(rows)//8));initial=rows[:split]
            def ingest(events,phase):
                order=list(ARMS);rng.shuffle(order)
                for arm in order:
                    sample=workers[arm].call(scope,"ingest",events=events)
                    require(sample.result.get("ok") is True,"ingest")
                    row=dict(scope=scope,consumers=n,arm=arm,phase=phase,sent=sample.sent,received=sample.received,client_cpu_ns=sample.client_cpu_ns,wall_ns=sample.wall_ns,source_calls=1)
                    ingests.append(row);timing[arm].append(row)
            ingest(initial,"initial")
            for phase_i,phase in enumerate(PHASES):
                if phase_i==2 and len(rows)>split:ingest(rows[split:],"append")
                current=initial if phase_i<2 else rows
                allids=demand_ids(current,ids,n,seed+sum(map(ord,scope)),workload)
                cache={};targets=[];o0=time.process_time_ns()
                for ks in allids:
                    k=tuple(ks)
                    if k not in cache:cache[k]=expected(current,scope,ks)
                    targets.append(cache[k])
                oracle_build_ns=time.process_time_ns()-o0
                order=list(ARMS);rng.shuffle(order)
                for arm in order:
                    b=brokers[arm];w=workers[arm];keys=list(w.consumer_tokens)[:n]
                    barrier=threading.Barrier(n)
                    def consumer(arg):
                        token,ks=arg
                        barrier.wait(timeout=10)
                        return request(b.port,token,scope,"query",timeout=10,mode="auto",ids=ks,force_direct=False)
                    at=len(b.stats);wall0=time.perf_counter_ns();cpu0=time.process_time_ns()
                    samples=list(pool.map(consumer,zip(keys,allids)))
                    cpu=time.process_time_ns()-cpu0;wall=time.perf_counter_ns()-wall0
                    calls=b.stats[at:]
                    require(sum(x["consumers"] for x in calls)==n,"broker calls")
                    ov=time.process_time_ns()
                    for sample,target in zip(samples,targets):verify(sample.result,target)
                    oracle_ns=time.process_time_ns()-ov
                    row=dict(scope=scope,consumers=n,arm=arm,phase=phase,oracle_verified=n,
                             upstream_sent=sum(x["sent"] for x in calls),upstream_received=sum(x["received"] for x in calls),
                             downstream_sent=sum(x.sent for x in samples),downstream_received=sum(x.received for x in samples),
                             source_calls=len(calls),cache_hits=sum(x["hits"] for x in calls),cache_refs=sum(x["refs"] for x in calls),
                             broker_consumer_cpu_ns=cpu,cohort_wall_ns=wall,
                             consumer_wall_ns=[s.wall_ns for s in samples],oracle_cpu_ns=oracle_ns,oracle_build_ns=oracle_build_ns)
                    reports.append(row);timing[arm].append(row)
        for arm,w in workers.items():
            durations=iter(w.times(expected=sum(r["source_calls"] for r in timing[arm])))
            for row in timing[arm]:row["source_cpu_ns"]=sum(next(durations) for _ in range(row["source_calls"]))
    aggregates={}
    for n in levels:
        aggregates[str(n)]={}
        for phase in PHASES:
            aggregates[str(n)][phase]={}
            for arm in ARMS:
                rows=[r for r in reports if r["consumers"]==n and r["phase"]==phase and r["arm"]==arm]
                sums={k:sum(r[k] for r in rows) for k in ("oracle_verified","upstream_sent","upstream_received","downstream_sent","downstream_received","source_calls","cache_hits","cache_refs","broker_consumer_cpu_ns","source_cpu_ns","cohort_wall_ns")}
                sums["total_cpu_ns"]=sums["broker_consumer_cpu_ns"]+sums["source_cpu_ns"]
                sums["upstream_bytes"]=sums["upstream_sent"]+sums["upstream_received"]
                sums["downstream_bytes"]=sums["downstream_sent"]+sums["downstream_received"]
                sums["total_bytes"]=sums["upstream_bytes"]+sums["downstream_bytes"]
                sums["p95_consumer_wall_ns"]=percentile([v for r in rows for v in r["consumer_wall_ns"]],.95)
                aggregates[str(n)][phase][arm]=sums
    return dict(workload=workload,nodes=nodes,oracle_passed=sum(r["oracle_verified"] for r in reports),aggregates=aggregates,reports=reports,ingest=ingests)

def main():
    p=argparse.ArgumentParser();p.add_argument("--nodes",type=int,default=128);p.add_argument("--levels",type=int,nargs="+",default=[1,8,16]);p.add_argument("--seed",type=int,default=2026);p.add_argument("--window-ms",type=float,default=2);p.add_argument("--workloads",nargs="+",choices=list(WORKLOADS),default=list(WORKLOADS));p.add_argument("--output",required=True);a=p.parse_args()
    if not 64<=a.nodes<=512 or a.nodes%64 or any(not 1<=n<=32 for n in a.levels) or len(set(a.levels))!=len(a.levels) or not 0<=a.window_ms<=10:p.error("bounds")
    data=dict(seed=a.seed,window_ms=a.window_ms,environment=dict(python=sys.version,platform=platform.platform()),boundary="Two actual framed loopback TCP legs; consumer concurrent waves, exclusive committed append barriers between waves; no WAN or real arrival trace, no concurrent writers in measured run. Source verifies every raw scope per cohort including cache hits. Total caller/broker process CPU + source handler CPU; oracle excluded; kernel/startup excluded.",rows=[])
    for workload in a.workloads:
        r=run_case(a.nodes,workload,a.seed,a.levels,a.window_ms);data["rows"].append(r)
        print(workload,r["oracle_passed"],flush=True)
    Path(a.output).write_text(json.dumps(data,indent=2)+"\n")
if __name__=="__main__":main()
