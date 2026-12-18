import copy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from relayfabric.core import Store
from evaluation.oracle import expected,verify,canonical,sha
from evaluation.reuse_candidate import ReuseDataPlane,EqualReuseSource
from evaluation.harness import Worker

TOKEN="test-reuse-valid-token"; SCOPE="cell-reuse"
def fixture(scope=SCOPE,n=12):
    return [dict(id=f"{scope}:{i:03}",scope=scope,node=i,seq=0,type="observation.v1",
                 value=[-1000000,-1,0,899,900,901,1000000][i%7],detail="synthetic-"+str(i)*300)
            for i in range(n)]

class TestVerifiedReuse(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name);self.rows=fixture()
    def worker(self,backend,suffix=""):
        return Worker(backend,self.path/f"{backend}{suffix}.db",self.path/f"{backend}{suffix}.log",token=TOKEN)
    def query(self,w,rows,ids=(),full=False):
        scope=rows[0]["scope"]
        return verify(w.call(scope,"query",mode="direct" if full else "auto",ids=list(ids)).result,
                      expected(rows,scope,list(ids),full=full))
    def ingest(self,w,rows):
        return w.call(rows[0]["scope"],"ingest",events=rows).result
    def test_append_retry_rollback_restart_and_selection(self):
        for backend in ("reuse","equal_reuse"):
            with self.subTest(backend=backend):
                with self.worker(backend) as w:
                    self.assertTrue(self.ingest(w,self.rows[:5])["ok"])
                    self.assertTrue(self.query(w,self.rows[:5]))
                    self.assertTrue(self.query(w,self.rows[:5],full=True))
                    self.assertTrue(self.ingest(w,self.rows[:5])["ok"])
                    self.assertFalse(self.ingest(w,[self.rows[5],dict(self.rows[0],value=10)])["ok"])
                    self.assertTrue(self.query(w,self.rows[:5]))
                    self.assertTrue(self.ingest(w,self.rows[5:])["ok"])
                    self.assertTrue(self.query(w,self.rows,[self.rows[7]["id"]]))
                    self.assertTrue(self.query(w,self.rows,full=True))
                with self.worker(backend) as w:
                    self.assertTrue(self.query(w,self.rows,full=True))
    def test_live_hot_cache_tamper_fails_closed(self):
        for backend,table,digest_col in (("reuse","events","hash"),("equal_reuse","evidence","digest")):
            identity=self.rows[1]["id"]
            for name,sql,params in (
                ("raw",f"UPDATE {table} SET raw=? WHERE id=?",(b"{}",identity)),
                ("tag","UPDATE projection SET tag=zeroblob(32) WHERE id=?",(identity,)),
                ("value","UPDATE projection SET value=432 WHERE id=?",(identity,)),
                ("seal","UPDATE projection_seal SET tag=zeroblob(32) WHERE scope=?",(SCOPE,)),
                ("missing","DELETE FROM projection WHERE id=?",(identity,)),
                ("coherent-raw",f"UPDATE {table} SET raw=?,{digest_col}=? WHERE id=?",(canonical(dict(self.rows[1],value=80)),sha(canonical(dict(self.rows[1],value=80))),identity)),
            ):
                with self.subTest(backend=backend,mutation=name),self.worker(backend,"-"+name) as w:
                    self.assertTrue(self.ingest(w,self.rows)["ok"])
                    self.assertTrue(self.query(w,self.rows))
                    self.assertTrue(self.query(w,self.rows))
                    with sqlite3.connect(self.path/f"{backend}-{name}.db") as db:db.execute(sql,params)
                    self.assertFalse(w.call(SCOPE,"query",mode="auto",ids=[]).result["ok"])
                    self.assertFalse(self.ingest(w,self.rows)["ok"])
    def test_scope_and_auth_after_cache_warm(self):
        for backend in ("reuse","equal_reuse"):
            with self.subTest(backend=backend),self.worker(backend) as w:
                self.assertTrue(self.ingest(w,self.rows)["ok"])
                self.assertTrue(self.query(w,self.rows))
                others=fixture("cell-other")
                self.assertTrue(self.ingest(w,others)["ok"])
                self.assertTrue(self.query(w,others))
                self.assertFalse(w.call(SCOPE,"query",mode="auto",ids=[others[0]["id"]]).result["ok"])
                from evaluation.wire import request
                self.assertFalse(request(w.port,"incorrect-token-long",SCOPE,"query",mode="auto",ids=[]).result["ok"])
                self.assertTrue(self.query(w,self.rows))
    def test_cache_bounded_and_eviction(self):
        store=Store(self.path/"bounded.db");self.addCleanup(store.close)
        engine=ReuseDataPlane(store,TOKEN,"cell-",self.path/"bounded.key")
        engine.ledger.max_scopes=2
        def req(scope,op,**kw):
            import gzip
            return json.loads(gzip.decompress(engine.process(dict(version="arf/1",scope=scope,op=op,token=TOKEN,**kw))))
        for i in range(4):
            rows=fixture(f"cell-{i}")
            self.assertTrue(req(rows[0]["scope"],"ingest",events=rows)["ok"])
            verify(req(rows[0]["scope"],"query",mode="auto",ids=[]),expected(rows,rows[0]["scope"],[]))
        self.assertLessEqual(len(engine.ledger._cache),2)
        self.assertIsNone(engine.ledger._snapshot)
        rows=fixture("cell-0")
        verify(req("cell-0","query",mode="direct",ids=[]),expected(rows,"cell-0",[],full=True))
