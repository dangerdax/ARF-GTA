"""Synthetic broker-to-source fanout proof, not a live sidecar.

Compare six arms on exactly the same authorized tasks. No benchmark weights
or money estimates; actual framed TCP bytes and client + handler CPU.
"""
import argparse
from contextlib import ExitStack
import json
import platform
from pathlib import Path
import random
import sys
import tempfile
import time
from .benchmark import fixtures, WORKLOADS
from .harness import Worker
from .oracle import expected,verify,require
from .union_client import expand_union

ARMS=("tuned_serial","projected_arf_serial","projected_arf_shared","projected_conventional_shared","raw_conventional_serial","raw_conventional_shared","projected_arf_union","projected_conventional_union","raw_conventional_union")
BACKENDS=("source","shared_arf","shared_projected","shared_raw")

def task_ids(rows,ids,count,seed):
    # Diverse requests with fixed cardinality, all alerts automatically included.
    rng=random.Random(seed)
    keys=[r["id"] for r in rows]
    return [list(ids)]+[sorted(rng.sample(keys,len(ids))) for _ in range(count-1)]

def totals(samples):
    return dict(requests=len(samples),consumers=sum(s["consumers"] for s in samples),
        wire_bytes=sum(s["sent"]+s["received"] for s in samples),
        cpu_ns=sum(s["client_cpu_ns"]+s["server_cpu_ns"] for s in samples),
        client_cpu_ns=sum(s["client_cpu_ns"] for s in samples),
        server_cpu_ns=sum(s["server_cpu_ns"] for s in samples),
        wall_ns=sum(s["wall_ns"] for s in samples),
        oracle_cpu_ns=sum(s["oracle_cpu_ns"] for s in samples))

def run_case(nodes,workload,seed,levels,repeats,expanded_only=False):
    enabled=ARMS[:6] if expanded_only else ARMS
    rng=random.Random(seed)
    ingest={b:[] for b in BACKENDS};groups={str(level):{arm:[] for arm in enabled} for level in levels}
    logs={b:[] for b in BACKENDS}
    oracle_build=0
    with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
        p=Path(tmp)
        ws={b:stack.enter_context(Worker(b,p/(b+".db"),p/(b+".log"))) for b in BACKENDS}
        require(len({w.proc.pid for w in ws.values()})==len(ws),"independent workers")
        def track(b,scope,op,label,n,targets=None,**kwargs):
            s=ws[b].call(scope,op,**kwargs)
            reconstruct_cpu=reconstruct_wall=0
            if kwargs.get("format")=="union":
                wall0=time.perf_counter_ns();cpu0=time.process_time_ns()
                expanded=expand_union(s.result,len(targets))
                reconstruct_cpu=time.process_time_ns()-cpu0;reconstruct_wall=time.perf_counter_ns()-wall0
            start=time.process_time_ns()
            if op=="ingest":
                require(s.result.get("ok") is True and s.result.get("committed_count")==len(kwargs["events"]),"ingestion error")
            elif kwargs.get("format")=="union":
                for item,t in zip(expanded,targets):verify(item,t)
            elif op=="fanout":
                require(type(s.result) is dict and set(s.result)=={"ok","version","results"} and s.result["ok"] is True and s.result["version"]=="arf/1","fanout envelope")
                require(len(s.result["results"])==len(targets),"fanout count")
                for item,t in zip(s.result["results"],targets):verify(item,t)
            else:verify(s.result,targets[0])
            row=dict(scope=scope,arm=label,consumers=n,sent=s.sent,received=s.received,client_cpu_ns=s.client_cpu_ns+reconstruct_cpu,wall_ns=s.wall_ns+reconstruct_wall,reconstruct_cpu_ns=reconstruct_cpu,oracle_cpu_ns=time.process_time_ns()-start if targets else 0)
            logs[b].append(row);return row
        tasks=[]
        for scope,rows,ids in fixtures(nodes,workload,seed):
            order=list(BACKENDS);rng.shuffle(order)
            for b in order: ingest[b].append(track(b,scope,"ingest","ingest",0,events=rows))
            allids=task_ids(rows,ids,max(levels),rng.randrange(2**32))
            t0=time.process_time_ns()
            cache={};targets=[]
            for keys in allids:
                k=tuple(keys)
                if k not in cache: cache[k]=expected(rows,scope,keys)
                targets.append(cache[k])
            oracle_build+=time.process_time_ns()-t0
            tasks.append((scope,allids,targets))
        for rep in range(repeats):
            for scope,allids,targets in tasks:
                order=list(levels);rng.shuffle(order)
                for n in order:
                    arms=list(enabled);rng.shuffle(arms)
                    for arm in arms:
                        if arm=="tuned_serial":
                            for ids,t in zip(allids[:n],targets[:n]):
                                groups[str(n)][arm].append(track("source",scope,"query",arm,1,[t],mode="auto",ids=ids))
                            continue
                        b="shared_projected" if arm.startswith("projected_conventional_") else ("shared_raw" if arm.startswith("raw_") else "shared_arf")
                        credentials=list(ws[b].consumer_tokens)[:n]
                        demands=[dict(credential=k,mode="auto",force_direct=False,ids=ids) for k,ids in zip(credentials,allids[:n])]
                        if arm.endswith("_serial"):
                            for d,t in zip(demands,targets[:n]):
                                groups[str(n)][arm].append(track(b,scope,"fanout",arm,1,[t],demands=[d]))
                        else: groups[str(n)][arm].append(track(b,scope,"fanout",arm,n,targets[:n],demands=demands,**({"format":"union"} if arm.endswith("_union") else {})))
        for b,w in ws.items():
            for row,ns in zip(logs[b],w.times(expected=len(logs[b]))):row["server_cpu_ns"]=ns
    agg={level:{arm:totals(samples) for arm,samples in armmap.items()} for level,armmap in groups.items()}
    for level,armmap in agg.items():
        require(len({x["consumers"] for x in armmap.values()})==1,"unequal consumer task count")
    return dict(workload=workload,nodes=nodes,scopes=len(tasks),repeats=repeats,oracle_build_cpu_ns=oracle_build,
                oracle_passed_consumers=sum(x["consumers"] for a in agg.values() for x in a.values()),
                ingestion={b:totals(v) for b,v in ingest.items()},levels=agg,samples=groups,ingest_samples=ingest)
def main():
    p=argparse.ArgumentParser();p.add_argument("--nodes",type=int,default=512);p.add_argument("--levels",type=int,nargs="+",default=[1,4,16,32]);p.add_argument("--repeats",type=int,default=1);p.add_argument("--seed",type=int,default=2026);p.add_argument("--workloads",nargs="+",choices=list(WORKLOADS),default=list(WORKLOADS));p.add_argument("--output",required=True);p.add_argument("--expanded-only",action="store_true",help="repeat initial six-arm experiment without union");a=p.parse_args()
    if not 1<=a.nodes<=4096 or not 1<=a.repeats<=10 or any(not 1<=v<=32 for v in a.levels) or len(set(a.levels))!=len(a.levels):p.error("bounds")
    out=dict(experiment="shared verification snapshot cohort",seed=a.seed,environment=dict(python=sys.version,platform=platform.platform()),boundary="Synthetic serial loopback, trusted broker to source only; no downstream consumer legs, no batching wait/concurrent arrivals; actual framed application bytes, caller + handler CPU; oracle separate; no real traffic, dollars or power; no cross-transaction cache.",rows=[])
    for w in a.workloads:
        r=run_case(a.nodes,w,a.seed,a.levels,a.repeats,a.expanded_only);out["rows"].append(r)
        print(w,r["oracle_passed_consumers"],{n:round(100*(1-a["projected_arf_shared"]["cpu_ns"]/a["projected_arf_serial"]["cpu_ns"]),1) for n,a in r["levels"].items()},flush=True)
    Path(a.output).write_text(json.dumps(out,indent=2)+"\n")
if __name__=="__main__":main()
