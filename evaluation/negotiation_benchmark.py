"""Preregistered calibration + held-out matched-state strategy comparisons."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from collections import OrderedDict
import hashlib
import json
from pathlib import Path
import platform
import random
import sys
import tempfile
import threading
import time
from .benchmark import WORKLOADS,fixtures,percentile
from .fresh_benchmark import renamed,demand_ids
from .harness import Worker
from .live_broker import Broker
from .wire import request
from .oracle import expected,verify,require
from .negotiation import choose,objective,STRATEGIES

PHASES=("cold","warm1","warm2","post_append","postwarm1","postwarm2")
CRITERIA=Path("docs/ARF_NEGOTIATION_SUCCESS_CRITERIA_2026-12-17.md")
CAL_SEED=2025
HELDOUT=(2026,2027)
N=16
NODES=128
WINDOW_MS=2

class Lane:
    def __init__(self,stack,path,name,variant,fixed):
        self.name,self.variant,self.fixed=name,variant,fixed
        self.workers={};self.timing={};self.broker=None
        if fixed!="direct":
            backend="shared_arf" if variant=="arf" else "shared_projected"
            w=stack.enter_context(Worker(backend,path/(name+"-shared.db"),path/(name+"-shared.log")))
            self.workers["shared"]=w;self.timing["shared"]=[]
            self.broker=stack.enter_context(Broker(w,cache=True,window_ms=WINDOW_MS));self.broker.learn_union=True
        if fixed in (None,"direct"):
            w=stack.enter_context(Worker("direct_bypass",path/(name+"-direct.db"),path/(name+"-direct.log")))
            self.workers["direct"]=w;self.timing["direct"]=[]
    def ingest(self,scope,events,phase):
        rows=[]
        for path,w in self.workers.items():
            s=w.call(scope,"ingest",events=events)
            require(s.result.get("ok") is True,"ingest")
            r=dict(scope=scope,lane=self.name,variant=self.variant,phase=phase,path=path,source_calls=1,cpu_ns=s.client_cpu_ns,bytes=s.sent+s.received,wall_ns=s.wall_ns)
            rows.append(r);self.timing[path].append(r)
        return rows
    def hints(self,scope):
        return len(self.broker.cache.hints(scope)) if self.broker else 0
    def copy_cache_from(self,other):
        self.broker.cache.scopes=OrderedDict((scope,dict(entries)) for scope,entries in other.broker.cache.scopes.items())
    def run(self,pool,scope,ids,targets,strategy,phase,decision_ns=0,estimates=None,reason="fixed"):
        direct=strategy=="direct";path="direct" if direct else "shared";w=self.workers[path]
        keys=list(w.consumer_tokens)[:len(ids)]
        if not direct:
            self.broker.strategy=strategy;at=len(self.broker.stats)
        else:at=0
        barrier=threading.Barrier(len(ids))
        def consumer(arg):
            tok,ks=arg;barrier.wait(timeout=10)
            return request(w.port if direct else self.broker.port,tok,scope,"query",timeout=10,mode="auto",ids=ks,force_direct=False)
        t0=time.perf_counter_ns();c0=time.process_time_ns();samples=list(pool.map(consumer,zip(keys,ids)));cpu=time.process_time_ns()-c0+decision_ns; wall=time.perf_counter_ns()-t0
        calls=[] if direct else self.broker.stats[at:]
        if not direct:require(sum(s["consumers"] for s in calls)==len(samples),"broker calls")
        v0=time.process_time_ns()
        for s,target in zip(samples,targets):verify(s.result,target)
        oracle=time.process_time_ns()-v0
        # Direct leg is accounted once in downstream (consumer->source), with
        # explicit separate direct_bytes field. Upstream zero on direct.
        row=dict(scope=scope,lane=self.name,variant=self.variant,phase=phase,strategy=strategy,reason=reason,consumers=len(samples),
                 cpu_ns=cpu,decision_cpu_ns=decision_ns,source_calls=len(samples) if direct else len(calls),
                 upstream_bytes=sum(s["sent"]+s["received"] for s in calls),downstream_bytes=sum(s.sent+s.received for s in samples),
                 direct_bytes=sum(s.sent+s.received for s in samples) if direct else 0,
                 cache_hits=sum(s["hits"] for s in calls),cache_refs=sum(s["refs"] for s in calls),
                 predictions=estimates or {},wall_ns=wall,consumer_wall_ns=[s.wall_ns for s in samples],oracle_cpu_ns=oracle)
        self.timing[path].append(row);return row
    def finalize(self):
        for path,w in self.workers.items():
            rows=self.timing[path];durations=iter(w.times(expected=sum(r["source_calls"] for r in rows)))
            for r in rows:
                r["source_cpu_ns"]=sum(next(durations) for _ in range(r["source_calls"]))
                r["total_cpu_ns"]=r["cpu_ns"]+r["source_cpu_ns"]
                r["total_bytes"]=r.get("bytes",r.get("upstream_bytes",0)+r.get("downstream_bytes",0))
                r["objective"]=objective(r["total_cpu_ns"],r["total_bytes"])
                if "consumers" in r:r["objective_per_consumer"]=r["objective"]/r["consumers"]

def run_case(workload,seed,profile=None):
    calibration=profile is None;rng=random.Random(seed);reports=[];ingests=[]
    with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
        path=Path(tmp);pool=stack.enter_context(ThreadPoolExecutor(max_workers=N))
        configs={f"{v}_{s}":(v,s) for v in ("arf","conventional") for s in STRATEGIES} if calibration else {
            "arf_adaptive":("arf",None),"conventional_adaptive":("conventional",None),
            "witness_reference":("arf","reference"),"witness_retransmit":("arf","retransmit"),"witness_direct":("arf","direct")}
        lanes={name:Lane(stack,path,name,v,s) for name,(v,s) in configs.items()}
        require(len({w.proc.pid for lane in lanes.values() for w in lane.workers.values()})==sum(len(l.workers) for l in lanes.values()),"separate sources")
        scopes=[renamed(scope,rows,ids,N) for scope,rows,ids in fixtures(NODES,workload,seed)]
        rng.shuffle(scopes)
        for scope,rows,ids in scopes:
            initial=rows[:56]
            def ingest(events,phase):
                order=list(lanes);rng.shuffle(order)
                for name in order:ingests.extend(lanes[name].ingest(scope,events,phase))
            ingest(initial,"initial")
            for i,phase in enumerate(PHASES):
                if i==3:ingest(rows[56:],"append")
                current=initial if i<3 else rows
                demands=demand_ids(current,ids,N,seed+sum(map(ord,scope)),workload)
                targets=[];cache={}
                for ks in demands:
                    k=tuple(ks)
                    if k not in cache:cache[k]=expected(current,scope,ks)
                    targets.append(cache[k])
                hint_counts={name:l.hints(scope) for name,l in lanes.items()}
                if not calibration:
                    for k in ("witness_reference","witness_retransmit"):
                        lanes[k].copy_cache_from(lanes["arf_adaptive"])
                        hint_counts[k]=lanes[k].hints(scope)
                order=list(lanes);rng.shuffle(order)
                for name in order:
                    lane=lanes[name];hints=hint_counts[name];pred=None;reason="fixed";decision_ns=0
                    if lane.fixed is None:
                        start=time.process_time_ns()
                        strategy,pred,reason=choose(profile,lane.variant,workload,phase,hints)
                        decision_ns=time.process_time_ns()-start
                    else:strategy=lane.fixed
                    row=lane.run(pool,scope,demands,targets,strategy,phase,decision_ns,pred,reason)
                    row["cache_hint_count"]=hints;reports.append(row)
        for lane in lanes.values():lane.finalize()
    return dict(workload=workload,oracle_passed=sum(r["consumers"] for r in reports),reports=reports,ingest=ingests)

def profile_from(data):
    profile={}
    for variant in ("arf","conventional"):
        profile[variant]={}
        for work in data["rows"]:
            profile[variant][work["workload"]]={}
            for phase in PHASES:
                profile[variant][work["workload"]][phase]={}
                for s in STRATEGIES:
                    rows=[r for r in work["reports"] if r["variant"]==variant and r["phase"]==phase and r["strategy"]==s]
                    n=sum(r["consumers"] for r in rows)
                    profile[variant][work["workload"]][phase][s]={"cpu_ns":sum(r["total_cpu_ns"] for r in rows)/n,"bytes":sum(r["total_bytes"] for r in rows)/n}
    return profile

def main():
    p=argparse.ArgumentParser();p.add_argument("--seed",type=int,required=True);p.add_argument("--calibration");p.add_argument("--output",required=True);p.add_argument("--smoke",action="store_true",help="one workload for pre-run harness validation; never held-out evaluation");a=p.parse_args()
    if a.calibration:
        if a.seed not in HELDOUT:p.error("held-out seed")
        cal=json.loads(Path(a.calibration).read_text())
        if cal["seed"]!=CAL_SEED or cal["smoke"]:p.error("require frozen full calibration")
        profile=profile_from(cal)
        hashcal=hashlib.sha256(Path(a.calibration).read_bytes()).hexdigest()
    else:
        if a.seed!=CAL_SEED:p.error("calibration seed")
        profile=None;hashcal=None
    data=dict(seed=a.seed,calibration=profile is None,calibration_sha256=hashcal,criteria_sha256=hashlib.sha256(CRITERIA.read_bytes()).hexdigest(),smoke=a.smoke,
              environment=dict(platform=platform.platform(),python=sys.version),consumer_wave=N,nodes=NODES,window_ms=WINDOW_MS,
              boundary="controlled concurrent loopback waves; separate independent source stores; both actual TCP legs; source handler + broker/consumer process CPU; direct leg single; matched prewave witness cache; oracle separate; weights per preregistration",rows=[])
    for work in (["telemetry"] if a.smoke else WORKLOADS):
        r=run_case(work,a.seed,profile);data["rows"].append(r);print(work,r["oracle_passed"],flush=True)
    Path(a.output).write_text(json.dumps(data,indent=2)+"\n")
if __name__=="__main__":main()
