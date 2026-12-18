"""Separate-process reference or candidate runner; per-handler CPU samples to file.

Instrument only evaluation wrappers; leave production services unmodified.
The direct process never imports relayfabric. The ARF process uses its original
Handler and DataPlane; lean is explicitly test-only and uses the same Handler. Server CPU covers request-handler work, excluding startup,
accept-loop CPU and instrumentation/logging, not a complete machine power metric.
"""
import argparse
import json
import os
import socketserver
import time

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--backend", choices=("source","arf","lean","projection","projected_source","projected_fused","shared_arf","shared_projected","shared_raw","direct_bypass","reuse","equal_reuse"), required=True)
    p.add_argument("--db", required=True)
    p.add_argument("--timings", required=True)
    a=p.parse_args()
    token=os.environ["EVAL_TOKEN"]
    prefix=os.environ.get("EVAL_SCOPE_PREFIX","cell-")
    if a.backend in ("arf","lean","projection","reuse"):
        from relayfabric.service import Handler, Server, DataPlane
        from relayfabric.core import Store
        store=Store(a.db)
        base=Handler
        def handler(instance):
            base.handle(instance)
        if a.backend=="reuse":
            from evaluation.reuse_candidate import ReuseDataPlane
            engine=ReuseDataPlane(store,token,prefix,a.db+".projection-key")
        elif a.backend=="lean":
            from evaluation.lean_candidate import LeanDataPlane
            engine=LeanDataPlane(store,token,prefix)
        elif a.backend=="projection":
            from evaluation.projected_candidate import ProjectedDataPlane
            engine=ProjectedDataPlane(store,token,prefix,a.db+".projection-key")
        else:
            engine=DataPlane(store, token, prefix)
    else:
        from .direct_source import DirectSource, handle_direct
        if a.backend=="direct_bypass":
            from .negotiation import AuthorizedDirectSource
            engine=AuthorizedDirectSource(a.db,token,prefix,json.loads(os.environ["EVAL_FANOUT_TOKENS"]))
        elif a.backend.startswith("shared_"):
            from .shared_snapshot import SharedSnapshot
            engine=SharedSnapshot(a.db,token,prefix,json.loads(os.environ["EVAL_FANOUT_TOKENS"]),a.backend)
        elif a.backend=="equal_reuse":
            from evaluation.reuse_candidate import EqualReuseSource
            engine=EqualReuseSource(a.db,token,prefix,a.db+".projection-key")
        elif a.backend in ("projected_source","projected_fused"):
            from evaluation.projected_source import ProjectedSQLSource
            engine=ProjectedSQLSource(a.db,token,prefix,a.db+".projection-key",fused=a.backend=="projected_fused")
        else:
            engine=DirectSource(a.db,token,prefix)
        store=engine
        if a.backend=="direct_bypass":
            class DirectServer(socketserver.TCPServer):
                request_queue_size=64
            Server=DirectServer
        else:
            Server=socketserver.TCPServer
        base=socketserver.BaseRequestHandler
        def handler(instance):
            handle_direct(instance.server, instance.request)
    try:
        with open(a.timings,"w",buffering=1) as log:
            class Timed(base):
                def handle(self):
                    t=time.process_time_ns()
                    try:
                        handler(self)
                    finally:
                        log.write(str(time.process_time_ns()-t)+"\n")
            with Server(("127.0.0.1",0),Timed) as server:
                if a.backend in ("arf","lean","projection","reuse"): server.plane=engine
                else: server.source=engine
                print(json.dumps({"port":server.server_address[1],"pid":os.getpid(),"backend":a.backend}),flush=True)
                server.serve_forever()
    finally:
        store.close()

if __name__=="__main__":
    main()
