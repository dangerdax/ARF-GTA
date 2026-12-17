"""Real loopback TCP, synthetic observations. Not a distributed/power/AI benchmark."""
import argparse
import hashlib
import json
import os
import random
import secrets
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from .benchmark import WORKLOADS
from .core import encode, summary
from .service import call

@contextmanager
def server(db, token):
    with subprocess.Popen([sys.executable,"-m","relayfabric.service","--db",str(db)],
                          env=dict(os.environ,ARF_TOKEN=token),stdout=subprocess.PIPE,text=True) as p:
        try:
            ready=json.loads(p.stdout.readline())
            yield ready["port"]
        finally:
            p.terminate()
            p.wait(timeout=10)

def run(nodes,workload):
    size,alert_fraction,pull_fraction,repetitive=WORKLOADS[workload]
    rng=random.Random(2026)
    alerts=set(rng.sample(range(nodes),round(nodes*alert_fraction)))
    pulls=set(rng.sample(range(nodes),round(nodes*pull_fraction)))
    token=secrets.token_hex(24)
    direct_bytes=auto_bytes=ingest_bytes=0
    direct_seconds=auto_seconds=0.0
    routes={"direct":0,"relay":0}
    checked=0
    with tempfile.TemporaryDirectory() as d, server(os.path.join(d,"arf.db"),token) as port:
        for start in range(0,nodes,64):
            scope=f"cell-{start//64:06d}"
            events=[]
            for i in range(start,min(start+64,nodes)):
                detail=("ab"*((size+1)//2))[:size] if repetitive else hashlib.shake_256(f"2026:{i}".encode()).hexdigest((size+1)//2)[:size]
                events.append({"type":"observation.v1","scope":scope,"id":f"{scope}:{i:08d}:0","node":i,"seq":0,
                               "value":950+i%51 if i in alerts else 200+i%101,"detail":detail})
            result,n=call(port,token,scope,"ingest",events=events)
            assert result["ok"] and result["committed_count"]==len(events)
            ingest_bytes+=n
            ids=[e["id"] for e in events if e["node"] in pulls]
            t=time.perf_counter()
            direct,n=call(port,token,scope,"query",mode="direct",ids=ids)
            direct_seconds+=time.perf_counter()-t; direct_bytes+=n
            t=time.perf_counter()
            auto,n=call(port,token,scope,"query",mode="auto",ids=ids)
            auto_seconds+=time.perf_counter()-t; auto_bytes+=n
            assert direct["ok"] and auto["ok"] and direct["summary"]==auto["summary"]==summary(events,scope)
            assert encode(direct["records"])==encode(events)
            expected=events if auto["route"]=="direct" else [e for e in events if e["node"] in pulls or e["node"] in alerts]
            assert encode(auto["records"])==encode(expected)
            checked+=len(events)
            routes[auto["route"]]+=1
    return {"workload":workload,"logical_sources":nodes,"groups":sum(routes.values()),"direct_route_groups":routes["direct"],
            "relay_route_groups":routes["relay"],"ingest_bytes_both_paths":ingest_bytes,"direct_query_bytes":direct_bytes,
            "adaptive_query_bytes":auto_bytes,"query_savings_pct":round(100*(1-auto_bytes/direct_bytes),3),
            "ingest_plus_query_savings_pct":round(100*(1-(ingest_bytes+auto_bytes)/(ingest_bytes+direct_bytes)),3),
            "exact_records_at_source":checked,"exact_aggregate_and_required_records":True,
            "direct_local_client_seconds":round(direct_seconds,4),"adaptive_local_client_seconds":round(auto_seconds,4)}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--nodes",nargs="+",type=int,default=[512,4096])
    p.add_argument("--output",required=True)
    a=p.parse_args()
    result={"boundary":"actual TCP loopback, both request and response frames; excludes TCP/IP headers and retransmission; local ingestion separately reported",
            "baseline":"same query and exact summary, all source records, gzip level 6",
            "limits":"single server process, synthetic data, serial clients, no TLS/production traffic/AI tokens/energy",
            "rows":[run(n,w) for n in a.nodes for w in WORKLOADS]}
    with open(a.output,"w") as f: json.dump(result,f,indent=2); f.write("\n")
if __name__=="__main__":
    main()
