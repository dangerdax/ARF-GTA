"""Exploratory in-process residual cProfile; no sockets, not end-to-end timing."""
import cProfile,json,gzip,pstats,tempfile
from pathlib import Path
from evaluation.benchmark import fixtures
from evaluation.oracle import expected,verify
from evaluation.lean_candidate import LeanDataPlane
from relayfabric.core import Store

def main():
    for workload in ("telemetry","small_records"):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/"lean.db")
            try:
                token="synthetic-residual-token"
                plane=LeanDataPlane(store,token,"cell-")
                queries=[]
                for scope,rows,ids in fixtures(4096,workload,2026):
                    q=dict(version="arf/1",scope=scope,token=token)
                    assert json.loads(gzip.decompress(plane.process(dict(q,op="ingest",events=rows))))["ok"]
                    queries.append((dict(q,op="query",mode="auto",ids=ids),expected(rows,scope,ids)))
                for q,t in queries: verify(json.loads(gzip.decompress(plane.process(q))),t)
                profiler=cProfile.Profile()
                profiler.enable()
                for q,t in queries: plane.process(q)
                profiler.disable()
                print(f"=== {workload}: 64 lean in-process query calls; cProfile overhead included")
                pstats.Stats(profiler).strip_dirs().sort_stats("cumulative").print_stats(20)
            finally: store.close()
if __name__=="__main__": main()
