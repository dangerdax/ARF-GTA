"""Current-transaction freshness, actual downstream transport, fail-closed."""
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from evaluation.harness import Worker
from evaluation.live_broker import Broker
from evaluation.delta_client import DeltaCache
from evaluation.wire import request
from evaluation.benchmark import fixtures
from evaluation.oracle import expected,verify
BACKENDS=("shared_arf","shared_projected","shared_raw")

class FreshBrokerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name)
        self.scope,self.rows,self.ids=next(fixtures(64,"full_retrieval",2026))
    def worker(self,b):return Worker(b,self.p/(b+".db"),self.p/(b+".log"))
    def call(self,broker,token,ids=None,scope=None):
        return request(broker.port,token,scope or self.scope,"query",timeout=10,mode="auto",ids=self.ids if ids is None else ids,force_direct=False).result
    def test_concurrent_warm_append_and_replay(self):
        for be in BACKENDS:
            with self.subTest(be=be),self.worker(be) as w:
                self.assertTrue(w.call(self.scope,"ingest",events=self.rows[:56]).result["ok"])
                ids=[r["id"] for r in self.rows[:56]]
                tokens=list(w.consumer_tokens)[:4]
                with Broker(w,cache=True,window_ms=3) as b,ThreadPoolExecutor(max_workers=4) as pool:
                    for _ in range(2):
                        for r in pool.map(lambda token:self.call(b,token,ids),tokens):verify(r,expected(self.rows[:56],self.scope,ids))
                    self.assertGreater(sum(x["hits"] for x in b.stats),0)
                    prior=len(b.stats);self.assertTrue(w.call(self.scope,"ingest",events=self.rows[56:]).result["ok"])
                    for r in pool.map(lambda token:self.call(b,token),tokens):verify(r,expected(self.rows,self.scope,self.ids))
                    self.assertGreater(sum(x["hits"] for x in b.stats[prior:]),0)
                    self.assertTrue(w.call(self.scope,"ingest",events=self.rows[56:]).result["ok"])
                    verify(self.call(b,tokens[0]),expected(self.rows,self.scope,self.ids))
    def test_cached_source_corruption_and_loss_never_succeed(self):
        for be in BACKENDS:
            with self.subTest(be=be),self.worker(be) as w:
                w.call(self.scope,"ingest",events=self.rows)
                with Broker(w,cache=True) as b:
                    token=list(w.consumer_tokens)[0];verify(self.call(b,token),expected(self.rows,self.scope,self.ids))
                    table="events" if be=="shared_arf" else "evidence"
                    with sqlite3.connect(w.db) as db:db.execute(f"UPDATE {table} SET raw=? WHERE id=?",(b"{}",self.rows[-1]["id"]))
                    self.assertFalse(self.call(b,token)["ok"])
                    w.stop()
                    self.assertFalse(self.call(b,token)["ok"])
    def test_cache_memory_corruption_and_scope_auth(self):
        with self.worker("shared_arf") as w:
            w.call(self.scope,"ingest",events=self.rows)
            with Broker(w,cache=True) as b:
                token=list(w.consumer_tokens)[0];verify(self.call(b,token),expected(self.rows,self.scope,self.ids))
                self.assertFalse(self.call(b,w.restricted_token)["ok"])
                self.assertFalse(self.call(b,"not-a-token")["ok"])
                entry=b.cache.scopes[self.scope];key=next(iter(entry));digest,_=entry[key];entry[key]=(digest,b"{}")
                self.assertFalse(self.call(b,token)["ok"])
    def test_overlapping_ingest_and_query_linearize_to_complete_snapshot(self):
        for be in BACKENDS:
            with self.subTest(be=be),self.worker(be) as w:
                w.call(self.scope,"ingest",events=self.rows[:56])
                old_ids=[r["id"] for r in self.rows[:56]]
                before=expected(self.rows[:56],self.scope,old_ids,full=True)
                after=expected(self.rows,self.scope,old_ids,full=True)
                token=list(w.consumer_tokens)[0]
                with Broker(w,cache=True) as b,ThreadPoolExecutor(max_workers=2) as pool:
                    verify(self.call(b,token,old_ids),before)
                    barrier=threading.Barrier(2)
                    def read():
                        barrier.wait(timeout=5)
                        return request(b.port,token,self.scope,"query",timeout=10,mode="direct",ids=old_ids,force_direct=True).result
                    def write():
                        barrier.wait(timeout=5)
                        return w.call(self.scope,"ingest",events=self.rows[56:]).result
                    query=pool.submit(read);update=pool.submit(write)
                    result=query.result();self.assertTrue(update.result()["ok"])
                    # Read may linearize before OR after a concurrent commit,
                    # but must match one entire snapshot, never a mixture.
                    target=before if result["summary"]["count"]==56 else after
                    verify(result,target)
                    verify(self.call(b,token,self.ids),expected(self.rows,self.scope,self.ids))
    def test_delta_reference_tamper_and_bounded_eviction(self):
        with self.worker("shared_projected") as w:
            w.call(self.scope,"ingest",events=self.rows)
            demand=dict(credential=list(w.consumer_tokens)[0],mode="auto",ids=self.ids,force_direct=False)
            result=w.call(self.scope,"fanout",demands=[demand],format="delta",known=[]).result
            small=DeltaCache(max_bytes=1);expanded,_,_=small.expand(self.scope,result,1)
            verify(expanded[0],expected(self.rows,self.scope,self.ids))
            self.assertEqual(small.hints(self.scope),[])
            fresh=DeltaCache();fresh.expand(self.scope,result,1)
            hint=fresh.hints(self.scope);delta=w.call(self.scope,"fanout",demands=[demand],format="delta",known=hint).result
            self.assertEqual(delta["records"],[])
            delta["refs"][0][1]="0"*64
            with self.assertRaises(ValueError):fresh.expand(self.scope,delta,1)
if __name__=="__main__":unittest.main()
