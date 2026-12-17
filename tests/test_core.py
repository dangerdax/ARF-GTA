import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from relayfabric.core import Store, encode, digest, summary, merge_summaries, Budget, thermal_accounting
from relayfabric.benchmark import run

ROOT=Path(__file__).resolve().parents[1]
def obs(i=0,scope="cell-0",value=900):
    return {"id":f"{scope}:{i}","scope":scope,"node":i,"seq":0,"value":value,"detail":"ascii-data","type":"observation.v1"}

class CoreTests(unittest.TestCase):
    def test_replay_after_crash_before_ack(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"sender.db"; dst=Path(tmp)/"receiver.db"
            s=Store(path); r=Store(dst)
            e=obs()
            with s.transaction(): 
                s.ingest(e); s.enqueue("m1",e["scope"],summary([e],e["scope"]))
            msg,wire=s.pending()[0]
            with r.transaction(): self.assertTrue(r.receive(msg,wire))
            s.close(); r.close() # simulates sender/receiver restart before acknowledgement
            s=Store(path); r=Store(dst)
            self.assertEqual(s.pending(),[(msg,wire)])
            self.assertEqual(s.get(e["id"],{"cell-0"}),encode(e))
            with r.transaction(): self.assertFalse(r.receive(msg,wire))
            with s.transaction(): s.ack(msg)
            self.assertEqual(s.pending(),[])
            self.assertEqual(r.db.execute("SELECT COUNT(*) FROM received").fetchone()[0],1)
            s.close();r.close()

    def test_actual_process_exit_after_commit(self):
        import sys
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"sender.db"
            source="""import json,os,sys
from relayfabric.core import Store
s=Store(sys.argv[1])
with s.transaction():
    s.ingest(json.loads(sys.argv[2]))
    s.enqueue('m-crash','cell-0',{'type':'notice.v1'})
os._exit(73)
"""
            proc=subprocess.run([sys.executable,"-c",source,str(path),json.dumps(obs())],cwd=ROOT)
            self.assertEqual(proc.returncode,73)
            s=Store(path)
            self.assertEqual(s.get(obs()["id"],{"cell-0"}),encode(obs()))
            self.assertEqual(s.manifest("cell-0",{"cell-0"}),[{"id":obs()["id"],"sha256":digest(encode(obs()))}])
            with self.assertRaises(PermissionError): s.manifest("cell-0",{"other"})
            self.assertEqual(len(s.pending()),1)
            s.close()

    def test_failed_transaction_rolls_back(self):
        s=Store(":memory:")
        with self.assertRaises(RuntimeError):
            with s.transaction():
                s.ingest(obs()); s.enqueue("m","cell-0",{"kind":"example"})
                raise RuntimeError("fault")
        self.assertEqual(s.pending(),[])
        with self.assertRaises(PermissionError): s.get(obs()["id"],{"cell-0"})
        s.close()

    def test_dedup_conflict_access_and_integrity(self):
        s=Store(":memory:")
        with s.transaction():
            self.assertEqual(s.ingest(obs()),s.ingest(obs()))
        self.assertEqual(s.db.execute("SELECT COUNT(*) FROM events").fetchone()[0],1)
        with self.assertRaises(ValueError):
            with s.transaction(): s.ingest(obs(value=901))
        with self.assertRaises(PermissionError): s.get(obs()["id"],{"other"})
        with self.assertRaises(ValueError):
            with s.transaction():
                s.db.execute("UPDATE events SET raw=?", (b"changed",))
                s.get(obs()["id"],{"cell-0"})
        s.close()

    def test_summary_exact_and_mixed_scope_rejected(self):
        a=summary([obs(0,"a",20),obs(1,"a",901)],"a")
        b=summary([obs(0,"b",40)],"b")
        result=merge_summaries([a,b])
        self.assertEqual((result["count"],result["sum"],result["min"],result["max"],result["alerts"]),(3,961,20,901,1))
        with self.assertRaises(ValueError): summary([obs(0,"a"),obs(0,"b")],"a")
        with self.assertRaises(ValueError): merge_summaries([a,a])

    def test_budget_damping(self):
        b=Budget(rate=2,capacity=3,queue_limit=2)
        self.assertTrue(b.admit(0)); self.assertTrue(b.admit(0))
        self.assertFalse(b.admit(0))
        b.complete(); self.assertTrue(b.admit(0))
        b.complete(); self.assertFalse(b.admit(0))
        self.assertTrue(b.admit(1))
        with self.assertRaises(ValueError): b.admit(-1)

    def test_thermal_accounting(self):
        e=thermal_accounting(100,90,30,45,20)
        self.assertEqual(e["avoided_electricity_kwh"],10)
        self.assertLess(e["ideal_heat_to_work_upper_bound_kwh"],3)
        self.assertIsNone(e["measured_generated_electricity_kwh"])
        with self.assertRaises(ValueError): thermal_accounting(100,90,100,45,20)

    @unittest.skipUnless(shutil.which("node"),"Node.js unavailable")
    def test_node_interop(self):
        events=[obs(1,value=21),obs(2,value=999)]
        req={"op":"summary.v1","scope":"cell-0","events":events}
        invalid={"op":"summary.v1","scope":"cell-0","events":[events[0],events[0]]}
        output=subprocess.run(["node",str(ROOT/"adapters"/"summary_worker.mjs")],
            input=json.dumps(req)+"\n"+json.dumps(invalid)+"\n", text=True,capture_output=True,check=True,timeout=10)
        good,bad=map(json.loads,output.stdout.splitlines())
        self.assertEqual(good,{"ok":True,"result":summary(events,"cell-0")})
        self.assertFalse(bad["ok"])

    def test_workloads_targets_and_no_overclaim(self):
        a=run(512,"telemetry")
        self.assertTrue(a["exact_aggregates"] and a["raw_record_integrity"])
        self.assertGreater(a["raw_savings_pct"],80)
        b=run(512,"full_retrieval")
        self.assertLess(b["raw_savings_pct"],0)
        self.assertTrue(b["exact_aggregates"] and b["raw_record_integrity"])


class RouterTests(unittest.TestCase):
    def test_direct_path_selector(self):
        from relayfabric.router import choose_route
        self.assertEqual(choose_route(100,10),"relay")
        self.assertEqual(choose_route(100,105),"direct")
        self.assertEqual(choose_route(100,98),"direct")
        self.assertEqual(choose_route(100,1,full_fidelity_required=True),"direct")

    def test_scope_version_budget_and_cost(self):
        from relayfabric.router import Facilitator, Capability
        f=Facilitator(Budget(1,3,1))
        f.register(Capability("x",1,"expensive","a",2,lambda p:p+1))
        f.register(Capability("x",1,"cheap","a",1,lambda p:p+1))
        f.register(Capability("x",1,"unhealthy","a",1,lambda p:False,healthy=False))
        self.assertEqual(f.execute("x",1,"a",{"a"},3,0),{"worker":"cheap","result":4})
        with self.assertRaises(PermissionError): f.execute("x",1,"a",{"b"},3,0)
        with self.assertRaises(LookupError): f.execute("x",2,"a",{"a"},3,0)
        f.execute("x",1,"a",{"a"},3,0); f.execute("x",1,"a",{"a"},3,0)
        with self.assertRaises(RuntimeError): f.execute("x",1,"a",{"a"},3,0)
        self.assertEqual(f.execute("x",1,"a",{"a"},3,1)["worker"],"cheap")

if __name__=="__main__": unittest.main()
