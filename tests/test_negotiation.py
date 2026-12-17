import tempfile
import unittest
from pathlib import Path
from evaluation.negotiation import choose,objective,STRATEGIES
from evaluation.harness import Worker
from evaluation.live_broker import Broker
from evaluation.benchmark import fixtures
from evaluation.wire import request
from evaluation.oracle import expected,verify

def profile():
    p={s:dict(cpu_ns=(i+1)*1000000,bytes=100) for i,s in enumerate(STRATEGIES)}
    return {"arf":{"telemetry":{"cold":{**p,"reference":{"cpu_ns":9000000,"bytes":100}},"warm":p}}}

class NegotiationTests(unittest.TestCase):
    def test_weight_and_direct_overrides(self):
        p=profile()
        self.assertEqual(objective(1000000,65536),2)
        self.assertEqual(choose(p,"arf","telemetry","warm",4)[0],"reference")
        self.assertEqual(choose(p,"arf","telemetry","warm",0)[0],"retransmit")
        self.assertEqual(choose(p,"arf","telemetry","warm",4,force_direct=True)[0],"direct")
        self.assertEqual(choose(p,"arf","telemetry","warm",4,breaker_open=True)[0],"direct")
        self.assertEqual(choose({},"arf","telemetry","warm",4,force_direct=True)[0],"direct")
        self.assertEqual(choose({},"arf","telemetry","warm",4,breaker_open=True)[0],"direct")
        self.assertEqual(choose({},"arf","telemetry","warm",4)[2],"invalid_calibration")
    def test_retransmit_warms_reference_with_current_source(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);scope,rows,ids=next(fixtures(64,"full_retrieval",2026))
            with Worker("shared_arf",p/"source.db",p/"source.log") as w:
                self.assertTrue(w.call(scope,"ingest",events=rows).result["ok"])
                with Broker(w,cache=True) as b:
                    b.strategy="retransmit";b.learn_union=True
                    tok=list(w.consumer_tokens)[0]
                    def query():return request(b.port,tok,scope,"query",mode="auto",ids=ids,force_direct=False).result
                    verify(query(),expected(rows,scope,ids));self.assertEqual(len(b.cache.hints(scope)),64)
                    b.strategy="reference";verify(query(),expected(rows,scope,ids))
                    self.assertEqual(b.stats[-1]["hits"],64)
                    w.stop();self.assertFalse(query()["ok"])
    def test_independent_bypass_auth_and_full_override_after_relay_loss(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);scope,rows,ids=next(fixtures(64,"telemetry",2026))
            with Worker("shared_arf",p/"relay.db",p/"relay.log") as relay,Worker("direct_bypass",p/"direct.db",p/"direct.log") as direct:
                for w in (relay,direct):self.assertTrue(w.call(scope,"ingest",events=rows).result["ok"])
                relay.stop()
                tok=list(direct.consumer_tokens)[0]
                def query(token,force=False):return request(direct.port,token,scope,"query",mode="auto",ids=ids,force_direct=force).result
                verify(query(tok),expected(rows,scope,ids))
                verify(query(tok,True),expected(rows,scope,ids,full=True))
                self.assertFalse(query(direct.restricted_token)["ok"])
                self.assertFalse(query(direct.token)["ok"])
if __name__=="__main__":unittest.main()
