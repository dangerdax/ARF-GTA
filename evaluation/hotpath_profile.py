"""Instrumented replay of original v0.3 query stages for authorized valid fixtures.

The original product is untouched. The replay mirrors original query execution
and checks byte-for-byte against uninstrumented DataPlane.process for every
sample and the independent oracle. CPU stage probes add overhead; do not use
these timings as end-to-end performance estimates. Auth, metrics, socket and
ingestion are outside this replay. Real framed TCP benchmark measures separately.
"""
import argparse
from collections import defaultdict
import gzip
import json
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from evaluation.benchmark import WORKLOADS, fixtures
from evaluation.oracle import expected, verify, require
from relayfabric import core, service
from relayfabric.cost import from_byte_sizes, choose_route_cost_aware

class Stages:
    def __init__(self):
        self.ns=defaultdict(int); self.calls=defaultdict(int)
    def measure(self,key,fn,*args,**kw):
        t=time.process_time_ns()
        try: return fn(*args,**kw)
        finally:
            self.ns[key]+=time.process_time_ns()-t
            self.calls[key]+=1

def replay(store, scope, ids, p):
    # Separate actual SQL cursor materialization from digest and JSON decoding.
    rows=p.measure("sqlite_read",lambda:list(store.db.execute(
        "SELECT hash,raw FROM events WHERE scope=? ORDER BY id",(scope,))))
    def check_raw(row):
        stored,raw=row
        if core.digest(raw)!=stored: raise ValueError("evidence integrity failure")
    events=[]
    for row in rows:
        p.measure("raw_sha256",check_raw,row)
        events.append(p.measure("observation_json_decode",json.loads,row[1]))
    def prepare():
        if not events: raise ValueError("no observations")
        by_id={e["id"]:e for e in events}
        if len(set(ids))!=len(ids) or not set(ids).issubset(by_id):
            raise ValueError("duplicate or unavailable record")
    p.measure("query_id_checks",prepare)
    # Time the unmodified actual summary implementation with its nested stages.
    original_validate,original_encode,original_digest=core.validate,core.encode,core.digest
    keys=("observation_validate","summary_canonical_json","summary_sha256")
    before=sum(p.ns[k] for k in keys)
    t=time.process_time_ns()
    with patch.object(core,"validate",lambda e:p.measure(keys[0],original_validate,e)), \
         patch.object(core,"encode",lambda o:p.measure(keys[1],original_encode,o)), \
         patch.object(core,"digest",lambda b:p.measure(keys[2],original_digest,b)):
        s=core.summary(events,scope)
    duration=time.process_time_ns()-t
    p.ns["summary_other"]+=max(0,duration-(sum(p.ns[k] for k in keys)-before))
    p.calls["summary_other"]+=1
    raw=p.measure("response_envelope",dict,ok=True,version=service.VERSION,summary=s,schema="summary.v1")
    direct_obj=p.measure("direct_object",dict,raw,route="direct",records=events)
    direct_json=p.measure("direct_json",core.encode,direct_obj)
    direct=p.measure("direct_gzip",gzip.compress,direct_json,compresslevel=6,mtime=0)
    if len(ids)==len(events): chosen=direct
    else:
        def selected_obj():
            required=set(ids)
            return dict(raw,route="relay",records=[e for e in events if e["id"] in required or e["value"]>=s["threshold"]])
        relay_obj=p.measure("relay_object_and_selection",selected_obj)
        relay_json=p.measure("relay_json",core.encode,relay_obj)
        relay=p.measure("relay_gzip",gzip.compress,relay_json,compresslevel=6,mtime=0)
        def decision():
            a,b=from_byte_sizes(len(direct)+4,len(relay)+4)
            return choose_route_cost_aware(a,b)
        chosen=relay if p.measure("route_decision",decision)=="relay" else direct
    return p.measure("frame",service.framed,chosen)

def case(workload,nodes,seed):
    token="synthetic-profile-private-test-token"
    groups=list(fixtures(nodes,workload,seed))
    with tempfile.TemporaryDirectory() as tmp:
        store=core.Store(Path(tmp)/"profile.db")
        try:
            plane=service.DataPlane(store,token,"cell-")
            for scope,rows,ids in groups:
                q=dict(scope=scope,token=token,version="arf/1",op="ingest",events=rows)
                require(json.loads(gzip.decompress(plane.process(q)))["ok"] is True,"ingest failed")
            plan=store.db.execute("EXPLAIN QUERY PLAN SELECT hash,raw FROM events WHERE scope=? ORDER BY id",(groups[0][0],)).fetchall()
            p=Stages()
            comparisons=0
            for scope,rows,ids in groups:
                q=dict(scope=scope,token=token,version="arf/1",op="query",mode="auto",ids=ids)
                observed=replay(store,scope,ids,p)
                authoritative=service.framed(plane.process(q))
                require(observed==authoritative,"instrumented replay drift")
                verify(json.loads(gzip.decompress(observed[4:])),expected(rows,scope,ids))
                comparisons+=1
            total=sum(p.ns.values())
            stages=[dict(stage=k,cpu_ns=v,calls=p.calls[k],pct=round(100*v/total,4)) for k,v in sorted(p.ns.items(),key=lambda t:-t[1])]
            return dict(workload=workload,logical_sources=nodes,queries=comparisons,byte_identical_to_original=comparisons,oracle_passed=comparisons,sqlite_plan=plan,staged_cpu_ns=total,stages=stages)
        finally: store.close()

def main():
    arg=argparse.ArgumentParser()
    arg.add_argument("--nodes",type=int,default=4096)
    arg.add_argument("--seed",type=int,default=2026)
    arg.add_argument("--output",required=True)
    args=arg.parse_args()
    report=dict(boundary="instrumented in-process valid-query stage replay; process CPU; no socket/auth/metrics/ingest; timing probes and summary monkeypatch overhead included; each response byte-identical to original and checked against independent oracle",
                results=[case(w,args.nodes,args.seed) for w in WORKLOADS],seed=args.seed)
    with open(args.output,"w") as file: json.dump(report,file,indent=2);file.write("\n")
    for row in report["results"]:
        buckets={s["stage"]:s["pct"] for s in row["stages"]}
        print(row["workload"],row["byte_identical_to_original"],buckets)
if __name__=="__main__": main()
