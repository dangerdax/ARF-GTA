"""Matched-representation comparison using original fixtures and independent oracle.
ALG_INPROCESS removes outer response encoding/gzip and transport (canonical
evidence hashing stays); DEPLOY_MULTIPROCESS measures actual framed TCP calls.
"""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import platform
import random
import statistics
import tempfile
import time
from unittest.mock import patch

from relayfabric.core import Store
from relayfabric.service import DataPlane
from .direct_source import DirectSource
from .lean_candidate import LeanDataPlane
from .projected_candidate import ProjectedDataPlane
from .projected_source import ProjectedSQLSource
from .reuse_candidate import ReuseDataPlane, EqualReuseSource
from .benchmark import fixtures, WORKLOADS
from .harness import Worker
from .oracle import expected, verify

ARMS=("source","arf","lean","projection","projected_fused","reuse","equal_reuse")
ARF_ARMS={"arf","lean","projection","reuse"}

def create(stack,root,name,boundary):
    db=root/(name+".db"); key=str(db)+".key"
    if boundary=="DEPLOY_MULTIPROCESS":
        w=stack.enter_context(Worker(name,db,root/(name+".log")))
        def call(scope,op,**fields):
            sample=w.call(scope,op,**fields)
            return sample.result,sample.client_cpu_ns,sample.wall_ns,sample.sent+sample.received
        return call,w
    token="isolated-inprocess-token"
    if name in ARF_ARMS:
        store=Store(db);stack.callback(store.close)
        cls={"arf":DataPlane,"lean":LeanDataPlane,"projection":ProjectedDataPlane,"reuse":ReuseDataPlane}[name]
        engine=cls(store,token,"cell-",key) if name in ("projection","reuse") else cls(store,token,"cell-")
    else:
        engine=(DirectSource(db,token,"cell-") if name=="source" else
                EqualReuseSource(db,token,"cell-",key) if name=="equal_reuse" else
                ProjectedSQLSource(db,token,"cell-",key,fused=True))
        stack.callback(engine.close)
    def call(scope,op,**fields):
        request=dict(version="arf/1",token=token,scope=scope,op=op,**fields)
        cpu_start=time.process_time_ns(); wall_start=time.perf_counter_ns()
        result=engine.process(request)
        wall=time.perf_counter_ns()-wall_start; cpu=time.process_time_ns()-cpu_start
        return result,cpu,wall,None
    return call,None

def quantile(xs,f):
    return sorted(xs)[min(len(xs)-1,int(f*len(xs)))]

def run(workload,nodes,rounds,seed,boundary):
    groups=list(fixtures(nodes,workload,seed))
    rng=random.Random(seed+31)
    samples=[]
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        if boundary=="ALG_INPROCESS":
            # Explicit modes bypass measured-gzip routing in original DataPlane.
            # Never use auto for an ARF arm in this experiment.
            for module in ("relayfabric.service","evaluation.lean_candidate","evaluation.projected_candidate"):
                stack.enter_context(patch(module+".compressed",lambda obj:obj))
        arms={name:create(stack,Path(tmp),name,boundary) for name in ARMS}
        logs={name:[] for name in ARMS}
        def execute(name,scope,op,trial,target,**fields):
            call,w=arms[name]
            result,cpu,wall,wire=call(scope,op,**fields)
            verify(result,target)
            # Compare identical representations, not just acceptable fidelity.
            if result["route"]!=("direct" if target.requires_full else "relay"):
                raise ValueError("representation mismatch")
            row=dict(arm=name,scope=scope,op=op,trial=trial,cpu_ns=cpu,wall_ns=wall,wire_bytes=wire)
            samples.append(row); logs[name].append(row)
        def ingest(scope,events,count,trial):
            order=list(ARMS);rng.shuffle(order)
            for name in order:
                # Count assertion belongs outside process(), not protocol fields.
                call,w=arms[name]
                result,cpu,wall,wire=call(scope,"ingest",events=events)
                if result.get("ok") is not True or result.get("committed_count")!=count:
                    raise ValueError("ingest mismatch")
                row=dict(arm=name,scope=scope,op="ingest",trial=trial,cpu_ns=cpu,wall_ns=wall,wire_bytes=wire)
                samples.append(row);logs[name].append(row)
        active={}
        for scope,rows,ids in groups:
            cut=max(1,len(rows)//2)
            active[scope]=rows[:cut]
            ingest(scope,rows[:cut],cut,-1)
        for trial in range(rounds):
            if trial==rounds//2:
                for scope,rows,ids in groups:
                    cut=len(active[scope])
                    if cut<len(rows): ingest(scope,rows[cut:],len(rows),trial)
                    active[scope]=rows
            for scope,rows,ids in groups:
                current=active[scope]
                ids_now=[e["id"] for e in current] if workload=="full_retrieval" else [i for i in ids if any(e["id"]==i for e in current)]
                # Vary query projections without changing evidence, every fifth round.
                if workload!="full_retrieval" and trial%5==4:
                    ids_now=[current[trial%len(current)]["id"]]
                target=expected(current,scope,ids_now,full=workload=="full_retrieval")
                order=list(ARMS);rng.shuffle(order)
                for name in order:
                    mode="direct" if target.requires_full else ("relay" if name in ARF_ARMS else "auto")
                    execute(name,scope,"query",trial,target,mode=mode,ids=ids_now)
        if boundary=="DEPLOY_MULTIPROCESS":
            for name,(_,worker) in arms.items():
                for row,server_ns in zip(logs[name],worker.times(expected=len(logs[name]))):
                    row["server_cpu_ns"]=server_ns;row["cpu_ns"]+=server_ns
    summary={}
    for name in ARMS:
        q=[s for s in samples if s["arm"]==name and s["op"]=="query"]
        i=[s for s in samples if s["arm"]==name and s["op"]=="ingest"]
        summary[name]=dict(queries=len(q),query_cpu_ns=sum(s["cpu_ns"] for s in q),
            ingest_cpu_ns=sum(s["cpu_ns"] for s in i),p95_wall_ns=quantile([s["wall_ns"] for s in q],.95),
            query_wire_bytes=sum(s["wire_bytes"] for s in q) if boundary=="DEPLOY_MULTIPROCESS" else None)
    paired={}
    for baseline in ("arf","source","projected_fused","equal_reuse"):
        a={};b={}
        for s in samples:
            if s["op"]!="query": continue
            target=a if s["arm"]=="reuse" else b if s["arm"]==baseline else None
            if target is not None: target[s["trial"]]=target.get(s["trial"],0)+s["cpu_ns"]
        ratios=[a[k]/b[k] for k in sorted(a)]
        boot=[statistics.median(rng.choices(ratios,k=len(ratios))) for _ in range(2000)]
        paired[baseline]={"paired_median":statistics.median(ratios),"exploratory_ci95":[quantile(boot,.025),quantile(boot,.975)]}
    return dict(workload=workload,summary=summary,paired_query_cpu_ratio=paired,samples=samples,
                oracle_verified=sum(x["queries"] for x in summary.values()))

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--boundary",choices=["ALG_INPROCESS","DEPLOY_MULTIPROCESS"],default="ALG_INPROCESS")
    ap.add_argument("--nodes",type=int,default=512);ap.add_argument("--rounds",type=int,default=30)
    ap.add_argument("--seed",type=int,default=2028);ap.add_argument("--output",required=True)
    args=ap.parse_args()
    if not 1<=args.nodes<=65536 or not 2<=args.rounds<=100:ap.error("bounds")
    result=dict(boundary=args.boundary,nodes=args.nodes,rounds=args.rounds,seed=args.seed,python=platform.python_version(),
        platform=platform.platform(),notes="Matched explicit representation; append at midpoint, randomized paired order; outer response encoding/gzip omitted in ALG_INPROCESS; canonical hashes retained; oracle outside timings; sequential single sandbox; no energy or production claim.",rows=[])
    for w in WORKLOADS:
        row=run(w,args.nodes,args.rounds,args.seed,args.boundary);result["rows"].append(row)
        print(w,row["oracle_verified"],row["paired_query_cpu_ratio"],flush=True)
    Path(args.output).write_text(json.dumps(result,indent=2)+"\n")
if __name__=="__main__": main()
