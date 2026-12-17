import json
import os
import secrets
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from relayfabric.core import encode, summary
from relayfabric.service import call
from relayfabric.wire_benchmark import server

class ServiceTests(unittest.TestCase):
    def test_protocol_security_integrity_routes_restart_and_node(self):
        token = secrets.token_hex(24)
        scope="cell-test"
        rows=[{"type":"observation.v1","scope":scope,"id":f"e{i}","node":i,"seq":0,
               "value":950 if i==3 else 10,"detail":secrets.token_hex(512)} for i in range(12)]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"store.db"
            with server(path,token) as port:
                def req(op,**fields):
                    return call(port,token,scope,op,**fields)[0]
                self.assertFalse(call(port,"wrong-token",scope,"ingest",events=rows)[0]["ok"])
                self.assertFalse(call(port,token,"private","ingest",events=rows)[0]["ok"])
                self.assertFalse(req("bogus")["ok"])
                self.assertEqual(req("ingest",events=rows)["committed_count"],12)
                self.assertEqual(req("ingest",events=rows)["committed_count"],12)
                new=dict(rows[0],id="new")
                conflict=dict(rows[0],value=1)
                self.assertFalse(req("ingest",events=[new,conflict])["ok"])
                self.assertFalse(req("query",mode="auto",ids=["new"])["ok"])
                self.assertFalse(req("query",mode="auto",ids=["missing"])["ok"])
                direct=req("query",mode="direct",ids=["e2"])
                auto=req("query",mode="auto",ids=["e2"])
                self.assertEqual(direct["route"],"direct")
                self.assertEqual(auto["route"],"relay")
                self.assertEqual(auto["summary"],summary(rows,scope))
                self.assertEqual(auto["summary"],direct["summary"])
                self.assertEqual(auto["records"],[rows[2],rows[3]])
                full=req("query",mode="auto",ids=[r["id"] for r in rows])
                self.assertEqual(full["route"],"direct")
                self.assertEqual(full["summary"]["count"],12)
                if shutil.which("node"):
                    raw=subprocess.check_output(["node","adapters/tcp_client.mjs",str(port),scope,"e2"],
                                                env=dict(os.environ,ARF_TOKEN=token),text=True)
                    self.assertEqual(json.loads(raw),auto)
            with server(path,token) as port:
                result,_=call(port,token,scope,"query",mode="direct",ids=[])
                self.assertEqual(result["summary"],summary(rows,scope))
                self.assertEqual(encode(result["records"]),encode(sorted(rows,key=lambda r:r["id"])))

    def test_auto_bypasses_when_no_benefit(self):
        token=secrets.token_hex(24)
        scope="cell-all-alert"
        e={"type":"observation.v1","scope":scope,"id":"a","node":1,"seq":0,"value":999,"detail":"x"}
        with tempfile.TemporaryDirectory() as d, server(Path(d)/"a.db",token) as port:
            self.assertTrue(call(port,token,scope,"ingest",events=[e])[0]["ok"])
            self.assertEqual(call(port,token,scope,"query",mode="auto",ids=[])[0]["route"],"direct")

if __name__=="__main__":
    unittest.main()
