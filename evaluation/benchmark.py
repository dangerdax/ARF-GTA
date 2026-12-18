"""Falsifiable synthetic comparison against independent full and tuned sources.

Run: python -m evaluation.benchmark --nodes 4096 --repeats 3 --output FILE
Outputs actual successful application frame counts, process CPU and latency.
No ARF implementation imports. No dollars, power, or internet-scale claims.
"""
import argparse
from contextlib import ExitStack
import hashlib
import json
import math
import platform
import random
import secrets
import sys
import tempfile
import time
from pathlib import Path
from .harness import Worker
from .oracle import expected, verify, require

WORKLOADS={
    "telemetry":(2048,.01,.01,False),
    "compressible":(2048,.01,.01,True),
    "high_alert":(2048,.20,.10,False),
    "full_retrieval":(2048,.01,1.0,False),
    "small_records":(32,.01,.01,False),
}
def fixtures(nodes, workload, seed):
    width,alert_rate,pull_rate,repetitive=WORKLOADS[workload]
    rng=random.Random(seed)
    alarm=set(rng.sample(range(nodes),round(nodes*alert_rate)))
    pull=set(rng.sample(range(nodes),round(nodes*pull_rate)))
    for start in range(0,nodes,64):
        scope=f"cell-{start//64:06}"
        records=[]
        for i in range(start,min(start+64,nodes)):
            detail=("ab"*((width+1)//2))[:width] if repetitive else hashlib.shake_256(f"{seed}:{i}".encode()).hexdigest((width+1)//2)[:width]
            records.append(dict(type="observation.v1",scope=scope,id=f"{scope}:{i:08}:0",node=i,seq=0,
                           value=(950+i%51) if i in alarm else (200+i%101),detail=detail))
        yield scope,records,[r["id"] for r in records if r["node"] in pull]

def percentile(vals,p):
    return sorted(vals)[max(0,math.ceil(len(vals)*p)-1)] if vals else None

def totals(samples):
    if not samples: return {"count":0}
    sent=sum(x["sent"] for x in samples); received=sum(x["received"] for x in samples)
    client=sum(x["client_cpu_ns"] for x in samples); server=sum(x["server_cpu_ns"] for x in samples)
    wall=[x["wall_ns"] for x in samples]
    return dict(count=len(samples),sent_bytes=sent,received_bytes=received,wire_bytes=sent+received,
                client_cpu_ns=client,server_cpu_ns=server,total_cpu_ns=client+server,
                oracle_verify_cpu_ns=sum(x.get("oracle_verify_cpu_ns",0) for x in samples),
                p50_wall_ns=percentile(wall,.5),p95_wall_ns=percentile(wall,.95),p99_wall_ns=percentile(wall,.99),
                wall_ns_total=sum(wall),
                full_responses=sum(x.get("route")=="direct" for x in samples),
                selected_responses=sum(x.get("route")=="relay" for x in samples))

def delta(a,b):
    return {"wire_bytes_saved":b["wire_bytes"]-a["wire_bytes"],
            "cpu_ns_saved":b["total_cpu_ns"]-a["total_cpu_ns"],
            "wire_savings_pct":round(100*(1-a["wire_bytes"]/b["wire_bytes"]),5),
            "cpu_savings_pct":round(100*(1-a["total_cpu_ns"]/b["total_cpu_ns"]),5),
            "pareto": "candidate_dominates" if a["wire_bytes"]<=b["wire_bytes"] and a["total_cpu_ns"]<=b["total_cpu_ns"] and (a["wire_bytes"]<b["wire_bytes"] or a["total_cpu_ns"]<b["total_cpu_ns"])
            else "baseline_dominates" if a["wire_bytes"]>=b["wire_bytes"] and a["total_cpu_ns"]>=b["total_cpu_ns"] and (a["wire_bytes"]>b["wire_bytes"] or a["total_cpu_ns"]>b["total_cpu_ns"]) else "tradeoff_or_equal"}

def combine(*arms):
    return {key:sum(x[key] for x in arms) for key in ("wire_bytes","total_cpu_ns")}

def run_case(nodes,workload,repeats,seed,groups_override=None,include_lean=False,include_projection=False):
    if include_projection: include_lean=True
    groups=list(fixtures(nodes,workload,seed) if groups_override is None else groups_override)
    rng=random.Random(seed+17)
    # Same request token LENGTH, independent tokens/authority.
    reports={"source_ingest":[],"arf_ingest":[],"source_full":[],"source_tuned":[],"arf_auto":[],"warmup":[]}
    logging={"source":[],"arf":[]}
    if include_lean:
        reports.update(lean_ingest=[],lean_auto=[])
        logging["lean"]=[]
    if include_projection:
        reports.update(projection_ingest=[],projection_auto=[],projected_source_ingest=[],projected_source_auto=[],projected_fused_ingest=[],projected_fused_auto=[])
        logging.update(projection=[],projected_source=[],projected_fused=[])
    oracle_build=0
    def track(worker,label,scope,op,target=None,**fields):
        s=worker.call(scope,op,**fields)
        ov=0
        if target is not None:
            start=time.process_time_ns()
            verify(s.result,target)
            ov=time.process_time_ns()-start
        else:
            require(s.result.get("ok") is True and s.result.get("committed_count")==len(fields["events"]),"ingest failed")
        row=dict(scope=scope,backend=worker.backend,arm=label,sent=s.sent,received=s.received,
                 client_cpu_ns=s.client_cpu_ns,wall_ns=s.wall_ns,
                 oracle_verify_cpu_ns=ov,route=s.result.get("route"))
        reports[label].append(row); logging[worker.backend].append(row)
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        with ExitStack() as stack:
            src=stack.enter_context(Worker("source",tmp/"source.db",tmp/"source.log"))
            arf=stack.enter_context(Worker("arf",tmp/"arf.db",tmp/"arf.log"))
            lean=stack.enter_context(Worker("lean",tmp/"lean.db",tmp/"lean.log")) if include_lean else None
            projection=stack.enter_context(Worker("projection",tmp/"projection.db",tmp/"projection.log")) if include_projection else None
            projected_source=stack.enter_context(Worker("projected_source",tmp/"projected_source.db",tmp/"projected_source.log")) if include_projection else None
            projected_fused=stack.enter_context(Worker("projected_fused",tmp/"projected_fused.db",tmp/"projected_fused.log")) if include_projection else None
            require(src.proc.pid!=arf.proc.pid and src.port!=arf.port and src.db!=arf.db,"not independent")
            # Ingest original source and ARF mirror separately.
            for scope,rows,ids in groups:
                # Randomize ingestion ordering to reduce systematic cache bias.
                arms=[(src,"source_ingest"),(arf,"arf_ingest")]
                if lean: arms.append((lean,"lean_ingest"))
                if projection: arms.extend([(projection,"projection_ingest"),(projected_source,"projected_source_ingest"),(projected_fused,"projected_fused_ingest")])
                rng.shuffle(arms)
                for w,label in arms: track(w,label,scope,"ingest",events=rows)
            # Compute oracle solely from complete fixture, never server results.
            targets=[]
            for scope,rows,ids in groups:
                start=time.process_time_ns()
                targets.append((scope,ids,expected(rows,scope,ids),expected(rows,scope,ids,full=True)))
                oracle_build+=time.process_time_ns()-start
            # One warm-up per arm total (separate from measured query samples).
            scope,ids,tuned,full=targets[0]
            warm=[(src,"direct",full),(src,"auto",tuned),(arf,"auto",tuned)]
            if lean: warm.append((lean,"auto",tuned))
            if projection: warm.extend([(projection,"auto",tuned),(projected_source,"auto",tuned),(projected_fused,"auto",tuned)])
            rng.shuffle(warm)
            for w,mode,t in warm: track(w,"warmup",scope,"query",target=t,mode=mode,ids=ids)
            for repeat in range(repeats):
                for scope,ids,tuned,full in targets:
                    arms=[(src,"source_full","direct",full),(src,"source_tuned","auto",tuned),(arf,"arf_auto","auto",tuned)]
                    if lean: arms.append((lean,"lean_auto","auto",tuned))
                    if projection: arms.extend([(projection,"projection_auto","auto",tuned),(projected_source,"projected_source_auto","auto",tuned),(projected_fused,"projected_fused_auto","auto",tuned)])
                    rng.shuffle(arms)
                    for w,label,mode,t in arms:
                        track(w,label,scope,"query",target=t,mode=mode,ids=ids)
                        reports[label][-1]["repeat"]=repeat
            # Handler samples are serial, in exactly the order of completed requests.
            for w in (w for w in (src,arf,lean,projection,projected_source,projected_fused) if w is not None):
                timing=w.times(expected=len(logging[w.backend]))
                for rec,t in zip(logging[w.backend],timing): rec["server_cpu_ns"]=t
    arms={k:totals(v) for k,v in reports.items()}
    actual=arms["arf_auto"]; full=arms["source_full"]; tuned=arms["source_tuned"]
    # Compare replacement (each route ingests once) and additive shadow/pilot mirror.
    direct_once=combine(arms["source_ingest"],tuned)
    arf_once=combine(arms["arf_ingest"],actual)
    shadow=combine(arms["source_ingest"],arms["arf_ingest"],actual)
    comparison={
        "arf_vs_full_query":delta(actual,full),
        "arf_vs_tuned_query":delta(actual,tuned),
        "arf_vs_tuned_replacement_ingest_query":delta(arf_once,direct_once),
        "arf_vs_tuned_with_incremental_mirror":delta(shadow,direct_once),
    }
    measured=["source_full","source_tuned","arf_auto"]
    if include_lean:
        candidate=arms["lean_auto"]
        comparison.update(lean_vs_arf_query=delta(candidate,actual),lean_vs_tuned_query=delta(candidate,tuned),
            lean_vs_tuned_replacement_ingest_query=delta(combine(arms["lean_ingest"],candidate),direct_once),
            lean_vs_tuned_with_incremental_mirror=delta(combine(arms["source_ingest"],arms["lean_ingest"],candidate),direct_once))
        measured.append("lean_auto")
    if include_projection:
        proj=arms["projection_auto"]; sqlp=arms["projected_source_auto"]
        proj_once=combine(arms["projection_ingest"],proj)
        sqlp_once=combine(arms["projected_source_ingest"],sqlp)
        comparison.update(projection_vs_lean_query=delta(proj,arms["lean_auto"]),
            projection_vs_tuned_query=delta(proj,tuned),
            projection_vs_projected_sql_query=delta(proj,sqlp),
            projection_vs_projected_fused_query=delta(proj,arms["projected_fused_auto"]),
            projected_sql_vs_tuned_query=delta(sqlp,tuned),
            projection_vs_lean_replacement_ingest_query=delta(proj_once,combine(arms["lean_ingest"],arms["lean_auto"])),
            projection_vs_tuned_replacement_ingest_query=delta(proj_once,direct_once),
            projection_vs_projected_sql_replacement_ingest_query=delta(proj_once,sqlp_once),
            projection_vs_projected_fused_replacement_ingest_query=delta(proj_once,combine(arms["projected_fused_ingest"],arms["projected_fused_auto"])),
            projection_vs_projected_sql_with_incremental_mirror=delta(combine(arms["projected_source_ingest"],arms["projection_ingest"],proj),sqlp_once),
            projection_vs_tuned_with_incremental_mirror=delta(combine(arms["source_ingest"],arms["projection_ingest"],proj),direct_once))
        measured.extend(["projection_auto","projected_source_auto","projected_fused_auto"])
    return {"workload":workload,"nodes":nodes,"scopes":len(groups),"query_repeats":repeats,
            "oracle_build_cpu_ns":oracle_build,"oracle_passed_measured_queries":sum(arms[k]["count"] for k in measured),
            "arms":arms,"comparison":comparison,"samples":reports}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--nodes",type=int,default=4096)
    p.add_argument("--repeats",type=int,default=3)
    p.add_argument("--seed",type=int,default=2026)
    p.add_argument("--workloads",nargs="+",choices=list(WORKLOADS),default=list(WORKLOADS))
    p.add_argument("--output",required=True)
    p.add_argument("--include-lean",action="store_true",help="compare research-only lean candidate; product remains frozen")
    p.add_argument("--include-projection",action="store_true",help="include projection and equivalent conventional projected source; implies lean")
    args=p.parse_args()
    if not 1<=args.nodes<=65536 or not 1<=args.repeats<=100: p.error("bounds")
    results={"experiment":"ARF v0.3 immutable code vs independent SQL direct baselines",
             "environment":{"python":sys.version,"platform":platform.platform(),"hostname_omitted":True},
             "seed":args.seed,"lean_experiment":args.include_lean or args.include_projection,"projection_experiment":args.include_projection,"boundary":{
                 "network":"successful request and response application TCP frame bytes including 4-byte prefixes; no TCP/IP headers, retransmits or failure bytes",
                 "cpu":"client serialization/transport/decompression/parse process CPU plus server request handler process CPU; excludes processes startup, accept-loop CPU, instrumentation, oracle (measured separately), and OS/kernel overhead",
                 "latency":"client elapsed time per request through decoded response; serial loopback, nearest-rank percentiles",
                 "fidelity":"same exact summary and provenance; raw records required by identical contract. Full vs selected representations; oracle computed from immutable fixtures",
                 "ingestion":"source ingestion once vs candidate ingestion once; additionally candidate mirror charged on top of original source ingestion. No ongoing real shadow baseline query cost charged in that mirror comparison; a full concurrent shadow run costs both query paths too.",
                 "limits":"synthetic fixtures, isolated loopback, SQLite FULL/WAL; no production data, concurrency, energy, model calls, or monetary claims"
             },"rows":[]}
    for w in args.workloads:
        row=run_case(args.nodes,w,args.repeats,args.seed,include_lean=args.include_lean,include_projection=args.include_projection)
        results["rows"].append(row)
        print(w,row["comparison"]["arf_vs_tuned_query"],row["comparison"].get("lean_vs_tuned_query"),row["comparison"].get("projection_vs_lean_query"),row["comparison"].get("projection_vs_projected_sql_query"),flush=True)
    with open(args.output,"w",encoding="utf-8") as file: json.dump(results,file,indent=2);file.write("\n")
if __name__=="__main__": main()
