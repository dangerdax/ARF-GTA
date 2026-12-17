"""Deterministic synthetic workload benchmark; wire payload byte accounting only."""
import argparse
import gzip
import hashlib
import json
import math
import random
import time
from .core import Store, encode, frame, summary, merge_summaries, digest

WORKLOADS={"telemetry":(2048,.01,.01,False),
           "compressible":(2048,.01,.01,True),
           "high_alert":(2048,.20,.10,False),
           "full_retrieval":(2048,.01,1.0,False),
           "small_records":(32,.01,.01,False)}

def run(nodes, workload="telemetry", group_size=64, seed=2026):
    if nodes <= 0 or group_size <= 0 or workload not in WORKLOADS:
        raise ValueError("invalid benchmark")
    size, alert_fraction, pull_fraction, repetitive=WORKLOADS[workload]
    rng=random.Random(seed)
    store=Store(":memory:")
    started=time.monotonic()
    baseline=baseline_gz=relay=relay_gz=0
    summaries=[]; ids=[]; alert_ids=set(); exact=0; allvalues=[]
    configured_alerts=set(rng.sample(range(nodes),round(nodes*alert_fraction)))
    fetched=set(rng.sample(range(nodes),round(nodes*pull_fraction)))
    # A cell stores its own detailed records; write durable data before computing metadata.
    for start in range(0,nodes,group_size):
        scope=f"cell-{start//group_size:06d}"
        events=[]
        with store.transaction():
            for i in range(start,min(start+group_size,nodes)):
                detail=("ab"*((size+1)//2))[:size] if repetitive else hashlib.shake_256(f"{seed}:{i}".encode()).hexdigest((size+1)//2)[:size]
                value=950+i%51 if i in configured_alerts else 200+i%101
                e={"type":"observation.v1","id":f"{scope}:{i:08d}:0","scope":scope,
                   "node":i,"seq":0,"value":value,"detail":detail}
                store.ingest(e)
                events.append(e); allvalues.append(value)
        s=summary(events,scope)
        summaries.append(s)
        # Same boundary/batching and same gzip codec on both alternatives.
        direct_frames=[frame(e) for e in events]
        rel_frames=[frame(s)]
        for e in events:
            i=e["node"]
            if i in configured_alerts:
                rel_frames.append(frame({"type":"alert.v1","observation":e}))
                alert_ids.add(e["id"])
            elif i in fetched:
                # Pull request and response both counted. Raw content must match byte-for-byte.
                req={"type":"fetch.v1","id":e["id"],"scope":scope}
                raw=store.get(e["id"],{scope})
                if raw != encode(e): raise ValueError("retrieval mismatch")
                rel_frames.extend((frame(req),frame({"type":"retrieval.v1","observation":json.loads(raw)})))
                exact+=1
            ids.append(e["id"])
        raw_a=b"".join(direct_frames); raw_b=b"".join(rel_frames)
        baseline+=len(raw_a); relay+=len(raw_b)
        baseline_gz+=len(gzip.compress(raw_a,compresslevel=6,mtime=0))
        relay_gz+=len(gzip.compress(raw_b,compresslevel=6,mtime=0))
    root=merge_summaries(summaries)
    accurate=(root["count"]==nodes and root["sum"]==sum(allvalues) and root["min"]==min(allvalues)
              and root["max"]==max(allvalues) and root["alerts"]==len(configured_alerts))
    # Verify *every* stored record is reconstructable, including records not transmitted.
    for scope in (s["scope"] for s in summaries):
        for e in store.events_for_scope(scope):
            if store.get(e["id"],{scope}) != encode(e): raise ValueError("retention mismatch")
    retained=store.db.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    store.close()
    return {"workload":workload,"logical_nodes":nodes,"groups":len(summaries),
            "detail_chars":size,"requested_records":len(fetched),"alerts":len(alert_ids),
            "exact_requested_and_alert_records":exact+len(alert_ids),
            "raw_baseline_bytes":baseline,"relay_bytes":relay,
            "gzip_baseline_bytes":baseline_gz,"gzip_relay_bytes":relay_gz,
            "raw_savings_pct":round(100*(1-relay/baseline),3),
            "gzip_savings_pct":round(100*(1-relay_gz/baseline_gz),3),
            "exact_aggregates":accurate,"retained_records":retained,
            "raw_record_integrity":retained==len(set(ids))==nodes,
            "hypothetical_llm_jobs_naive":nodes,"hypothetical_alert_only_llm_jobs":len(alert_ids),
            "local_simulator_seconds":round(time.monotonic()-started,4)}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--nodes",nargs="+",type=int,default=[8,64,512,4096])
    p.add_argument("--workloads",nargs="+",choices=list(WORKLOADS),default=list(WORKLOADS))
    p.add_argument("--output")
    a=p.parse_args()
    rows=[run(n,w) for n in a.nodes for w in a.workloads]
    result={"boundary":"simulated cross-cell uplink application bytes; no actual sockets, TLS, routing or production power metering",
            "baseline":"same observations in per-cell batches; raw and gzip level 6 comparisons",
            "model_calls":"hypothetical eligible tasks only; no LLM invocation, tokens, costs or energy measured",
            "rows":rows}
    raw=json.dumps(result,indent=2)
    if a.output:
        with open(a.output,"w",encoding="utf-8") as f: f.write(raw+"\n")
    else: print(raw)
if __name__=="__main__": main()
