"""Independent oracle mutation tests and real TCP/process failure cases."""
import copy
import json
import random
import socketserver
import struct
import threading
import sqlite3
import tempfile
import unittest
from pathlib import Path
from evaluation.oracle import expected, verify, FidelityError
from evaluation.harness import Worker, Gateway
from evaluation.wire import TransportFault, ProtocolFault, request, read_packet

SCOPE="cell-proof"
def rows(scope=SCOPE):
    return [dict(id=f"{scope}:{i:02}",scope=scope,node=i,seq=0,value=v,
                 detail=f"synthetic:{i}",type="observation.v1")
            for i,v in enumerate([-1000000,-2,0,899,900,901,1000000])]

def reference_payload(target, route="relay"):
    return dict(ok=True,version="arf/1",schema="summary.v1",
                summary=json.loads(target.summary_bytes),route=route,
                records=[json.loads(x) for x in (target.required_records if route=="relay" else target.full_records)])

def ingest(worker, data):
    response=worker.call(data[0]["scope"],"ingest",events=data).result
    if response.get("ok") is not True: raise RuntimeError(response)

class OracleTests(unittest.TestCase):
    def test_boundaries_and_non_ordered_input(self):
        data=rows()
        ids=[data[1]["id"]]
        target=expected(list(reversed(data)), SCOPE, ids)
        s=json.loads(target.summary_bytes)
        self.assertEqual((s["count"],s["sum"],s["min"],s["max"],s["alerts"]),(7,2698,-1000000,1000000,3))
        self.assertTrue(verify(reference_payload(target),target))
        self.assertTrue(verify(reference_payload(target,"direct"),target))
        self.assertEqual(len(target.required_records),4)
        # Golden manifest computed with a separate Node SHA-256 implementation.
        self.assertEqual(target.manifest,"7de690007b319243d16e5e506711fe1b3fbf1532598270037a54f570c3118519")

    def test_oracle_rejects_independent_mutations(self):
        data=rows(); target=expected(data,SCOPE,[data[2]["id"]])
        result=reference_payload(target)
        mutations=[
            lambda r: r["summary"].__setitem__("count",8),
            lambda r: r["summary"].__setitem__("sum",r["summary"]["sum"]+1),
            lambda r: r["summary"].__setitem__("min",-999999),
            lambda r: r["summary"].__setitem__("max",999999),
            lambda r: r["summary"].__setitem__("alerts",2),
            lambda r: r["summary"].__setitem__("threshold",901),
            lambda r: r["summary"].__setitem__("manifest_sha256","0"*64),
            lambda r: r["summary"].__setitem__("scope","cell-other"),
            lambda r: r["records"].pop(),
            lambda r: r["records"].append(copy.deepcopy(r["records"][0])),
            lambda r: r["records"].append(copy.deepcopy(data[0])),
            lambda r: r["records"][0].__setitem__("detail","changed"),
            lambda r: r["records"][0].__setitem__("scope","cell-other"),
            lambda r: r["records"][0].__setitem__("value",False),
            lambda r: r["records"].reverse(),
            lambda r: r.__setitem__("ok",1),
            lambda r: r.__setitem__("schema","summary.v9"),
            lambda r: r.__setitem__("route","unknown"),
        ]
        for i, mutate in enumerate(mutations):
            with self.subTest(mutation=i):
                wrong=copy.deepcopy(result); mutate(wrong)
                with self.assertRaises(FidelityError): verify(wrong,target)

    def test_invalid_queries_and_fixtures(self):
        data=rows()
        for invalid in ([],data+[data[0]],data+[dict(data[0],id="other",scope="cell-other")],
                        [dict(data[0],value=True)], [dict(data[0],detail="")]):
            with self.subTest(invalid=len(invalid)):
                with self.assertRaises(FidelityError): expected(invalid,SCOPE,[])
        for ids in ([data[0]["id"]]*2,["unknown"]):
            with self.assertRaises(FidelityError): expected(data,SCOPE,ids)
        target=expected(data,SCOPE,[],full=True)
        with self.assertRaises(FidelityError): verify(reference_payload(target),target)

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        self.data=rows()
        self.ids=[self.data[1]["id"]]
        self.target=expected(self.data,SCOPE,self.ids)
    def worker(self,name,suffix="",token=None,prefix="cell-"):
        return Worker(name,self.folder/(name+".db"),self.folder/(name+suffix+".log"),token=token,prefix=prefix)
    def test_bypass_works_without_arf_then_with_arf_stopped(self):
        with self.worker("source") as direct:
            ingest(direct,self.data)
            first,sample=Gateway(direct).execute(SCOPE,self.ids,self.target)
            self.assertEqual(first,"source")
            self.assertTrue(sample.result["ok"])
            with self.worker("arf") as arf:
                ingest(arf,self.data)
                gateway=Gateway(direct,arf)
                before=arf.times(expected=1)
                self.assertEqual(gateway.execute(SCOPE,self.ids,self.target,route="source")[0],"source")
                self.assertEqual(arf.times(expected=1),before)
                self.assertEqual(gateway.execute(SCOPE,self.ids,self.target,route="arf")[0],"arf")
                arf.times(expected=2)
                arf.stop()
                # Remove candidate database to prove the source is independent.
                for p in self.folder.glob("arf.db*"): p.unlink()
                self.assertEqual(gateway.execute(SCOPE,self.ids,self.target,route="source")[0],"source")
                with self.assertRaises(TransportFault):
                    gateway.execute(SCOPE,self.ids,self.target,route="arf")
                self.assertEqual(gateway.execute(SCOPE,self.ids,self.target,route="arf",allow_transport_fallback=True)[0],"source")
            full=expected(self.data,SCOPE,self.ids,full=True)
            self.assertEqual(Gateway(direct).execute(SCOPE,self.ids,full)[1].result["route"],"direct")
    def test_stale_snapshot_denial_never_fall_back(self):
        with self.worker("source") as direct,self.worker("arf") as arf:
            ingest(direct,self.data); ingest(arf,self.data[:-1])
            gateway=Gateway(direct,arf)
            with self.assertRaises(FidelityError):
                gateway.execute(SCOPE,self.ids,self.target,route="arf",allow_transport_fallback=True)
            direct.times(expected=1)
            original=arf.token
            arf.token="wrong-token"
            try:
                with self.assertRaises(FidelityError):
                    gateway.execute(SCOPE,self.ids,self.target,route="arf",allow_transport_fallback=True)
            finally: arf.token=original
            direct.times(expected=1)
    def test_candidate_tamper_and_restart(self):
        with self.worker("source") as direct:
            ingest(direct,self.data)
            with self.worker("arf") as arf: ingest(arf,self.data)
            with self.worker("arf","-restart") as arf:
                self.assertEqual(Gateway(direct,arf).execute(SCOPE,self.ids,self.target,route="arf")[0],"arf")
            with sqlite3.connect(self.folder/"arf.db") as db:
                db.execute("UPDATE events SET raw=? WHERE id=?", (b'{}',self.data[0]["id"]))
            with self.worker("arf","-tamper") as arf:
                with self.assertRaises(FidelityError):
                    Gateway(direct,arf).execute(SCOPE,self.ids,self.target,route="arf",allow_transport_fallback=True)
                direct.times(expected=1)
                self.assertEqual(Gateway(direct,arf).execute(SCOPE,self.ids,self.target)[0],"source")
    def test_both_paths_fail_closed_when_source_unavailable_or_unauthorized(self):
        with self.worker("source") as direct,self.worker("arf") as arf:
            ingest(direct,self.data); ingest(arf,self.data)
            gateway=Gateway(direct,arf)
            saved=direct.token; direct.token="wrong"
            with self.assertRaises(FidelityError): gateway.execute(SCOPE,self.ids,self.target)
            direct.token=saved
            wrong=expected(rows("cell-other"),"cell-other",[])
            with self.assertRaises(FidelityError): gateway.execute(SCOPE,self.ids,wrong)
            direct.stop(); arf.stop()
            with self.assertRaises(TransportFault):
                gateway.execute(SCOPE,self.ids,self.target,route="arf",allow_transport_fallback=True)
    def test_source_integrity_and_atomic_collision(self):
        with self.worker("source") as direct:
            ingest(direct,self.data)
            new=dict(self.data[0],id="new")
            collision=dict(self.data[0],value=12)
            self.assertFalse(direct.call(SCOPE,"ingest",events=[new,collision]).result["ok"])
            self.assertTrue(verify(direct.call(SCOPE,"query",mode="auto",ids=self.ids).result,self.target))
            self.assertFalse(direct.call(SCOPE,"query",mode="auto",ids=["new"]).result["ok"])
        with sqlite3.connect(self.folder/"source.db") as db:
            db.execute("UPDATE evidence SET raw=? WHERE id=?", (b'{}',self.data[0]["id"]))
        with self.worker("source","-tamper") as direct:
            self.assertFalse(direct.call(SCOPE,"query",mode="auto",ids=self.ids).result["ok"])
    def test_protocol_faults_do_not_fall_back(self):
        # Actual TCP server returns an invalid (zero-length) frame. This is a
        # protocol violation rather than a connectivity failure, so no fallback.
        class BadHandler(socketserver.BaseRequestHandler):
            def handle(self):
                read_packet(self.request)
                self.request.sendall(struct.pack(">I",0))
        class Malformed:
            def __init__(self,port): self.port=port
            def call(self,scope,op,**fields):
                return request(self.port,"untrusted-test-token",scope,op,**fields)
        with socketserver.TCPServer(("127.0.0.1",0),BadHandler) as faulty:
            thread=threading.Thread(target=faulty.handle_request)
            thread.start()
            try:
                with self.worker("source") as direct:
                    ingest(direct,self.data)
                    with self.assertRaises(ProtocolFault):
                        Gateway(direct,Malformed(faulty.server_address[1])).execute(SCOPE,self.ids,self.target,route="arf",allow_transport_fallback=True)
                    direct.times(expected=1)
            finally:
                thread.join(timeout=3)
            self.assertFalse(thread.is_alive())
    def test_random_generated_snapshots_against_both_paths(self):
        rng=random.Random(501)
        with self.worker("source") as direct,self.worker("arf") as arf:
            for case in range(12):
                scope=f"cell-random-{case}"
                data=[dict(id=f"{scope}:{i:03}",scope=scope,node=i,seq=0,
                      value=rng.choice([-1000000,-1,0,899,900,1000000]),
                      detail="x"*rng.randrange(1,101),type="observation.v1") for i in range(1+case*3)]
                rng.shuffle(data)
                ids=[x["id"] for x in rng.sample(data,case % len(data))]
                for w in (direct,arf):
                    ingest(w,data)
                    for full in (False,True):
                        target=expected(data,scope,ids,full=full)
                        result=w.call(scope,"query",mode="direct" if full else "auto",ids=ids).result
                        self.assertTrue(verify(result,target))

if __name__=="__main__": unittest.main()
