"""Projection research gates: independent exactness, integrity and atomicity."""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from evaluation.harness import Worker, Gateway
from evaluation.oracle import expected,verify,FidelityError,canonical
from evaluation.projected_candidate import ProjectedDataPlane
from evaluation.projected_source import ProjectedSQLSource
from relayfabric.core import Store

SCOPE="cell-projection"
BACKENDS=("projection","projected_source")
def fixture(scope=SCOPE,n=12):
    return [dict(id=f"{scope}:{i:03}",scope=scope,node=i,seq=0,type="observation.v1",
                 value=[-1000000,-1,0,899,900,901,1000000][i%7],
                 detail="synthetic-"+str(i)*300) for i in range(n)]

class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.d=Path(self.temp.name);self.rows=fixture();self.ids=[self.rows[0]["id"]]
    def worker(self,backend,suffix=""):
        return Worker(backend,self.d/f"{backend}{suffix}.db",self.d/f"{backend}{suffix}.log")
    def ingest(self,w,rows=None):
        rows=self.rows if rows is None else rows
        res=w.call(rows[0]["scope"],"ingest",events=rows).result
        self.assertTrue(res["ok"],res)
    def raw_table(self,backend):
        return ("events","hash") if backend=="projection" else ("evidence","digest")

    def test_independent_derivation_and_exact_query_modes(self):
        for backend in (*BACKENDS,"projected_fused"):
            with self.subTest(backend=backend),self.worker(backend) as w:
                self.ingest(w,self.rows[::-1])
                for mode in ("auto","direct"):
                    self.assertTrue(verify(w.call(SCOPE,"query",mode=mode,ids=self.ids).result,
                                           expected(self.rows,SCOPE,self.ids,full=mode=="direct")))
                if backend=="projection":
                    self.assertTrue(verify(w.call(SCOPE,"query",mode="relay",ids=self.ids,force_direct=True).result,
                                           expected(self.rows,SCOPE,self.ids,full=True)))
                allids=[r["id"] for r in self.rows]
                self.assertTrue(verify(w.call(SCOPE,"query",mode="auto",ids=allids).result,
                                       expected(self.rows,SCOPE,allids,full=True)))
                self.assertFalse(w.call(SCOPE,"query",mode="auto",ids=["unknown"]).result["ok"])
                self.assertFalse(w.call(SCOPE,"query",mode="auto",ids=self.ids*2).result["ok"])
            table,hashcol=self.raw_table(backend)
            with sqlite3.connect(self.d/f"{backend}.db") as db:
                rows=db.execute(f"SELECT e.id,e.raw,e.{hashcol},p.scope,p.raw_digest,p.value,p.raw_size,p.alert FROM {table} e JOIN projection p ON p.id=e.id ORDER BY e.id").fetchall()
                self.assertEqual(len(rows),len(self.rows))
                for identity,raw,digest,scope,pdigest,v,size,alert in rows:
                    obj=json.loads(raw)
                    independently_canonical=canonical(obj)
                    independently_digest=hashlib.sha256(independently_canonical).hexdigest()
                    self.assertEqual(raw,independently_canonical)
                    self.assertEqual((identity,scope,digest,pdigest,v,size,alert),
                                     (obj["id"],obj["scope"],independently_digest,independently_digest,
                                      obj["value"],len(raw),int(obj["value"]>=900)))

    def test_tamper_matrix_both_arms(self):
        # Includes an unrequested, nonalert row: its raw evidence MUST still be checked.
        identity=self.rows[1]["id"]
        for backend in BACKENDS:
            table,hashcol=self.raw_table(backend)
            cases={
              "raw": (f"UPDATE {table} SET raw=? WHERE id=?",(b"{}",identity)),
              "raw_and_hash": (f"UPDATE {table} SET raw=?,{hashcol}=? WHERE id=?",(b"{}",hashlib.sha256(b"{}").hexdigest(),identity)),
              "projection_value":("UPDATE projection SET value=777 WHERE id=?",(identity,)),
              "projection_alert":("UPDATE projection SET alert=1-alert WHERE id=?",(identity,)),
              "projection_size":("UPDATE projection SET raw_size=raw_size+1 WHERE id=?",(identity,)),
              "projection_tag":("UPDATE projection SET tag=zeroblob(32) WHERE id=?",(identity,)),
              "projection_missing":("DELETE FROM projection WHERE id=?",(identity,)),
              "raw_missing":(f"DELETE FROM {table} WHERE id=?",(identity,)),
              "projection_scope":("UPDATE projection SET scope='cell-other' WHERE id=?",(identity,)),
              "seal_missing":("DELETE FROM projection_seal WHERE scope=?",(SCOPE,)),
              "seal_count":("UPDATE projection_seal SET count=count-1 WHERE scope=?",(SCOPE,)),
              "seal_tag":("UPDATE projection_seal SET tag=zeroblob(32) WHERE scope=?",(SCOPE,)),
              "both_missing":None,
              "forged_coherent_fields":None,
            }
            for name,case in cases.items():
                with self.subTest(backend=backend,mutation=name):
                    suffix="-"+name
                    with self.worker(backend,suffix) as w: self.ingest(w)
                    path=self.d/f"{backend}{suffix}.db"
                    with sqlite3.connect(path) as db:
                        if name=="both_missing":
                            db.execute("DELETE FROM projection WHERE id=?",(identity,))
                            db.execute(f"DELETE FROM {table} WHERE id=?",(identity,))
                        elif name=="forged_coherent_fields":
                            obj=dict(self.rows[1],value=999)
                            raw=canonical(obj);digest=hashlib.sha256(raw).hexdigest()
                            db.execute(f"UPDATE {table} SET raw=?,{hashcol}=? WHERE id=?",(raw,digest,identity))
                            db.execute("UPDATE projection SET raw_digest=?,value=?,raw_size=?,alert=1 WHERE id=?",
                                       (digest,999,len(raw),identity))
                        else: db.execute(*case)
                    with self.worker(backend,suffix) as w:
                        self.assertFalse(w.call(SCOPE,"query",mode="auto",ids=self.ids).result["ok"])
                        # Re-ingest must not silently repair/reseal a damaged snapshot.
                        self.assertFalse(w.call(SCOPE,"ingest",events=self.rows).result["ok"])

    def test_append_retry_collision_and_restart_both_arms(self):
        for backend in BACKENDS:
            with self.subTest(backend=backend):
                full=self.rows
                with self.worker(backend) as w:
                    self.ingest(w,full[:4]);self.ingest(w,full[:4])
                    self.assertTrue(verify(w.call(SCOPE,"query",mode="auto",ids=[]).result,expected(full[:4],SCOPE,[])))
                    new=dict(full[4]);collision=dict(full[0],value=456)
                    self.assertFalse(w.call(SCOPE,"ingest",events=[new,collision]).result["ok"])
                    self.assertTrue(verify(w.call(SCOPE,"query",mode="auto",ids=[]).result,expected(full[:4],SCOPE,[])))
                    self.ingest(w,full[4:])
                with self.worker(backend) as w:
                    self.assertTrue(verify(w.call(SCOPE,"query",mode="direct",ids=[]).result,
                                           expected(full,SCOPE,[],full=True)))

    def test_actual_process_exit_before_commit_both_arms(self):
        # Fork an evaluation process (separate Python interpreter); exit abruptly
        # after raw/projection/seal writes and before the transaction commit.
        script="""import sys,json,os
from relayfabric.core import Store
from evaluation.projected_candidate import ProjectedDataPlane
from evaluation.projected_source import ProjectedSQLSource
backend,path,key,fixture=sys.argv[1:]
token='crash-injection-test-token'
if backend=='projection':
    engine=ProjectedDataPlane(Store(path),token,'cell-',key)
else:
    engine=ProjectedSQLSource(path,token,'cell-',key)
old=engine.ledger._seal
def crash_after_seal(scope,rows):
    old(scope,rows);os._exit(91)
engine.ledger._seal=crash_after_seal
engine.process(dict(version='arf/1',op='ingest',scope='cell-projection',token=token,events=json.load(open(fixture))))
raise RuntimeError('crash not triggered')
"""
        new=self.rows[5:]
        file=self.d/"new.json";file.write_text(json.dumps(new))
        for backend in BACKENDS:
            with self.subTest(backend=backend):
                with self.worker(backend) as w:self.ingest(w,self.rows[:5])
                path=self.d/f"{backend}.db";key=Path(str(path)+".projection-key")
                proc=subprocess.run([sys.executable,"-c",script,backend,str(path),str(key),str(file)],capture_output=True)
                self.assertEqual(proc.returncode,91,proc.stderr.decode())
                with self.worker(backend) as w:
                    self.assertTrue(verify(w.call(SCOPE,"query",mode="auto",ids=[]).result,expected(self.rows[:5],SCOPE,[])))
                    self.ingest(w,new)
                    self.assertTrue(verify(w.call(SCOPE,"query",mode="auto",ids=[]).result,expected(self.rows,SCOPE,[])))

    def test_missing_key_and_wrong_key_fail_closed(self):
        for backend in BACKENDS:
            with self.subTest(backend=backend):
                with self.worker(backend) as w:self.ingest(w)
                dbpath=self.d/f"{backend}.db";key=Path(str(dbpath)+".projection-key")
                good=key.read_bytes();key.unlink()
                if backend=="projection":
                    store=Store(dbpath)
                    try:
                        with self.assertRaises(ValueError):
                            ProjectedDataPlane(store,"test-token-for-key-loss","cell-",key)
                    finally:store.close()
                else:
                    with self.assertRaises(ValueError):
                        ProjectedSQLSource(dbpath,"test-token-for-key-loss","cell-",key)
                key.write_bytes(b"\x00"*32);key.chmod(0o600)
                self.assertNotEqual(key.read_bytes(),good)
                with self.worker(backend) as w:
                    self.assertFalse(w.call(SCOPE,"query",mode="auto",ids=[]).result["ok"])
                key.write_bytes(good);key.chmod(0o600)
                with self.worker(backend) as w:
                    self.assertTrue(verify(w.call(SCOPE,"query",mode="auto",ids=self.ids).result,expected(self.rows,SCOPE,self.ids)))

    def test_stale_projection_source_independent_gateway(self):
        with self.worker("source") as direct,self.worker("projection") as p:
            self.ingest(direct);self.ingest(p,self.rows[:-1])
            target=expected(self.rows,SCOPE,self.ids)
            gateway=Gateway(direct,p)
            with self.assertRaises(FidelityError):
                gateway.execute(SCOPE,self.ids,target,route="arf",allow_transport_fallback=True)
            direct.times(expected=1)
            old=p.token;p.token="incorrect"
            with self.assertRaises(FidelityError):
                gateway.execute(SCOPE,self.ids,target,route="arf",allow_transport_fallback=True)
            p.token=old;direct.times(expected=1)
            p.stop()
            self.assertEqual(gateway.execute(SCOPE,self.ids,target,route="arf",allow_transport_fallback=True)[0],"source")

if __name__=="__main__":unittest.main()
