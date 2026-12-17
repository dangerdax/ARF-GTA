"""Multi-consumer research gates; production and independent oracle unchanged."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from evaluation.harness import Worker
from evaluation.oracle import expected,verify
from evaluation.benchmark import fixtures
from evaluation.union_client import expand_union
from copy import deepcopy
BACKENDS=("shared_arf","shared_projected","shared_raw")

class SharedSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)
        self.scope,self.rows,self.ids=next(fixtures(64,"telemetry",2026))
    def worker(self,backend):
        return Worker(backend,self.path/(backend+".db"),self.path/(backend+".log"))
    def demands(self,w,ids=None):
        keys=list(w.consumer_tokens)
        return [dict(credential=keys[0],mode="auto",force_direct=False,ids=self.ids if ids is None else ids),
                dict(credential=keys[1],mode="relay",force_direct=False,ids=[self.rows[3]["id"]]),
                dict(credential=keys[2],mode="auto",force_direct=True,ids=[])]
    def ingest(self,w,rows=None):
        self.assertTrue(w.call(self.scope,"ingest",events=self.rows if rows is None else rows).result["ok"])
    def verify_batch(self,w,demands,rows=None):
        ans=w.call(self.scope,"fanout",demands=demands).result
        self.assertEqual(set(ans),{"ok","version","results"});self.assertTrue(ans["ok"])
        self.assertEqual(len(ans["results"]),len(demands))
        for d,r in zip(demands,ans["results"]):
            self.assertTrue(verify(r,expected(self.rows if rows is None else rows,self.scope,d["ids"],full=d["mode"]=="direct" or d["force_direct"])))
        return ans
    def test_heterogeneous_demands_and_no_cross_consumer_record_leak(self):
        for b in BACKENDS:
            with self.subTest(b=b),self.worker(b) as w:
                self.ingest(w);d=self.demands(w)
                a=self.verify_batch(w,d)
                self.assertEqual(a["results"][2]["route"],"direct")
                self.assertNotIn(self.rows[3]["id"],[x["id"] for x in a["results"][0]["records"]] if self.rows[3]["value"]<900 and self.rows[3]["id"] not in self.ids else [])
    def test_reject_unknown_credential_scope_duplicate_and_invalid_demand(self):
        for b in BACKENDS:
            with self.subTest(b=b),self.worker(b) as w:
                self.ingest(w)
                for change in ({"credential":"invalid"},{"credential":w.restricted_token},{"credential":list(w.consumer_tokens)[0]},{"ids":["missing"]},{"ids":[self.rows[0]["id"]]*2},{"force_direct":"yes"}):
                    d=self.demands(w);d[1].update(change)
                    result=w.call(self.scope,"fanout",demands=d).result
                    self.assertFalse(result["ok"]);self.assertNotIn("results",result)
                self.verify_batch(w,self.demands(w))
    def test_fresh_snapshot_after_append_and_restart(self):
        for b in BACKENDS:
            with self.subTest(b=b):
                with self.worker(b) as w:
                    self.ingest(w,self.rows[:10]);d=self.demands(w,[])
                    old=self.verify_batch(w,d,self.rows[:10])
                    self.ingest(w,self.rows[10:]);new=self.verify_batch(w,d)
                    self.assertNotEqual(old["results"][0]["summary"],new["results"][0]["summary"])
                with self.worker(b) as w: self.verify_batch(w,self.demands(w))
    def test_corruption_after_success_rejects_entire_batch(self):
        for b in BACKENDS:
            with self.subTest(b=b),self.worker(b) as w:
                self.ingest(w);d=self.demands(w,[]);self.verify_batch(w,d)
                # Omitted raw evidence is still hashed on next batch.
                table="events" if b=="shared_arf" else "evidence"
                with sqlite3.connect(w.db) as db: db.execute(f"UPDATE {table} SET raw=? WHERE id=?",(b"{}",self.rows[-1]["id"]))
                r=w.call(self.scope,"fanout",demands=d).result
                self.assertFalse(r["ok"]);self.assertNotIn("results",r)
    def test_union_lossless_and_bad_references(self):
        for b in BACKENDS:
            with self.subTest(b=b),self.worker(b) as w:
                self.ingest(w);d=self.demands(w)
                ans=w.call(self.scope,"fanout",demands=d,format="union").result
                expanded=expand_union(ans,len(d))
                for demand,result in zip(d,expanded):
                    verify(result,expected(self.rows,self.scope,demand["ids"],full=demand["force_direct"]))
                self.assertEqual(expanded,self.verify_batch(w,d)["results"])
                for change in ("duplicate","missing_ref","unused","count"):
                    bad=deepcopy(ans)
                    if change=="duplicate":bad["records"].append(bad["records"][0])
                    elif change=="missing_ref":bad["selections"][0]["ids"]=["missing"]
                    elif change=="unused":bad["selections"]=[dict(route="relay",ids=[])]*len(d)
                    else:bad["selections"].pop()
                    with self.assertRaises(ValueError):expand_union(bad,len(d))
                d[0]["credential"]=w.restricted_token
                self.assertFalse(w.call(self.scope,"fanout",demands=d,format="union").result["ok"])
    def test_batch_limit_and_all_records(self):
        for b in BACKENDS:
            with self.subTest(b=b),self.worker(b) as w:
                self.ingest(w);ks=list(w.consumer_tokens)[:32]
                ds=[dict(credential=k,mode="auto",force_direct=False,ids=[r["id"] for r in self.rows]) for k in ks[:2]]
                self.verify_batch(w,ds)
                r=w.call(self.scope,"fanout",demands=ds*17).result
                self.assertFalse(r["ok"])
if __name__=="__main__":unittest.main()
