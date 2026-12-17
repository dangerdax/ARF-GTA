"""Research-only lean path gate: unchanged fidelity and force-direct semantics."""
import gzip
import json
import random
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from evaluation.lean_candidate import LeanDataPlane
from evaluation.harness import Worker,Gateway
from evaluation.oracle import expected,verify,FidelityError
from evaluation.wire import TransportFault
from relayfabric.core import Store
from relayfabric.service import compressed

def make(scope,n=30):
    return [dict(id=f"{scope}:{i:04}",scope=scope,node=i,seq=0,type="observation.v1",
                 value=900 if i==2 else (-1 if i==3 else i),
                 detail=("r"+str(i))*400) for i in range(n)]

class LeanTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.d=Path(self.t.name);self.scope="cell-lean"
        self.rows=make(self.scope);self.ids=[self.rows[1]["id"]]
    def worker(self,backend,suffix=""):
        return Worker(backend,self.d/f"{backend}.db",self.d/f"{backend}{suffix}.log")
    def ingest(self,w,rows=None):
        rows=rows or self.rows
        self.assertTrue(w.call(rows[0]["scope"],"ingest",events=rows).result["ok"])
    def test_tcp_modes_and_force_direct(self):
        with self.worker("lean") as lean:
            self.ingest(lean)
            for mode,force,expect_route in (("auto",False,"relay"),("relay",False,"relay"),
                                           ("direct",False,"direct"),("auto",True,"direct"),
                                           ("relay",True,"direct")):
                req=lean.call(self.scope,"query",mode=mode,ids=self.ids,force_direct=force).result
                self.assertEqual(req["route"],expect_route)
                self.assertTrue(verify(req,expected(self.rows,self.scope,self.ids,full=expect_route=="direct")))
            ids=[r["id"] for r in self.rows]
            self.assertTrue(verify(lean.call(self.scope,"query",mode="relay",ids=ids).result,expected(self.rows,self.scope,ids,full=True)))
            for ids in ([self.ids[0]]*2,["missing"]):
                self.assertFalse(lean.call(self.scope,"query",mode="auto",ids=ids).result["ok"])
    def test_candidate_auth_and_stale_fail_closed_without_fallback(self):
        with self.worker("source") as source,self.worker("lean") as lean:
            self.ingest(source); self.ingest(lean,self.rows[:-1])
            target=expected(self.rows,self.scope,self.ids)
            g=Gateway(source,lean)
            with self.assertRaises(FidelityError):
                g.execute(self.scope,self.ids,target,route="arf",allow_transport_fallback=True)
            source.times(expected=1)
            old=lean.token; lean.token="incorrect"
            with self.assertRaises(FidelityError):
                g.execute(self.scope,self.ids,target,route="arf",allow_transport_fallback=True)
            lean.token=old
            source.times(expected=1)
            lean.stop()
            self.assertEqual(g.execute(self.scope,self.ids,target,route="arf",allow_transport_fallback=True)[0],"source")
    def test_restart_tamper_atomic_collision_and_source_bypass(self):
        target=expected(self.rows,self.scope,self.ids)
        with self.worker("source") as source:
            self.ingest(source)
            with self.worker("lean") as lean:
                self.ingest(lean)
                duplicate=dict(self.rows[0],value=123)
                new=dict(self.rows[0],id="new")
                self.assertFalse(lean.call(self.scope,"ingest",events=[new,duplicate]).result["ok"])
                self.assertFalse(lean.call(self.scope,"query",mode="auto",ids=["new"]).result["ok"])
            with self.worker("lean","-restart") as lean:
                self.assertTrue(verify(lean.call(self.scope,"query",mode="auto",ids=self.ids).result,target))
            with sqlite3.connect(self.d/"lean.db") as db:
                db.execute("UPDATE events SET raw=? WHERE id=?",(b'{}', self.rows[-1]["id"]))
            with self.worker("lean","-tamper") as lean:
                # Corrupt an unrequested non-alert; still detect it.
                self.assertFalse(lean.call(self.scope,"query",mode="auto",ids=self.ids).result["ok"])
                with self.assertRaises(FidelityError):
                    Gateway(source,lean).execute(self.scope,self.ids,target,route="arf",allow_transport_fallback=True)
                self.assertEqual(Gateway(source,lean).execute(self.scope,self.ids,target,route="source")[0],"source")
    def test_one_compression_per_query_and_no_benefit(self):
        store=Store(self.d/"instrument.db")
        self.addCleanup(store.close)
        plane=LeanDataPlane(store,"synthetic-token-123456","cell-")
        q=dict(version="arf/1",token="synthetic-token-123456",scope=self.scope)
        plane.process(dict(q,op="ingest",events=self.rows))
        with patch("evaluation.lean_candidate.compressed",wraps=compressed) as call:
            for ids,mode in ((self.ids,"auto"),(self.ids,"direct"),([r["id"] for r in self.rows[:-1]],"auto")):
                before=call.call_count
                result=json.loads(gzip.decompress(plane.process(dict(q,op="query",mode=mode,ids=ids))))
                self.assertEqual(call.call_count,before+1)
                self.assertTrue(verify(result,expected(self.rows,self.scope,ids,full=mode=="direct")))
            # Near-complete required records go direct by heuristic; no extra compression.
            self.assertEqual(result["route"],"direct")
    def test_randomized_independent_oracle_and_tight_contract(self):
        rng=random.Random(9901)
        with self.worker("lean") as lean:
            for n in (1,2,32,64,127,512):
                scope=f"cell-lean-{n}"
                rows=make(scope,n)
                for r in rows:
                    r["value"]=rng.choice([-1000000,-1,0,899,900,1000000])
                    r["detail"]="X"*rng.randint(1,256)
                rng.shuffle(rows)
                self.ingest(lean,rows)
                for ids in ([],[r["id"] for r in rows[:max(1,n//3)]],[r["id"] for r in rows]):
                    t=expected(rows,scope,ids)
                    self.assertTrue(verify(lean.call(scope,"query",mode="auto",ids=ids).result,t))

if __name__=="__main__": unittest.main()
