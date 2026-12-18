import unittest
from fusion_release.route_intelligence import ShadowSelector, Observation
from fusion_release.policy import Candidate
class RouteTest(unittest.TestCase):
    def setUp(self):
        self.s=ShadowSelector(); self.a=Candidate('whole',10000000,1,10000000,0,{},{}); self.b=Candidate('whole-zstd',1000000,1,10000000,0,{},{},10000000)
        self.p=(80,40,350*1048576,600*1048576)
    def run_policy(self): return self.s.evaluate([self.a,self.b],self.a,10000000,self.p,'x')
    def test_cold(self): self.assertEqual(self.run_policy()['recommended'],'whole')
    def test_verified(self): self.assertFalse(self.s.observe(Observation('whole','x',1,1,False)))
    def test_calibrated(self):
        for _ in range(24):
            for c in (self.a,self.b): self.s.observe(Observation(c.name,'x',1,1,True))
        r=self.run_policy(); self.assertEqual(r['recommended'],'whole-zstd'); self.assertEqual(r['executed'],'whole')
    def test_drift(self):
        for _ in range(24): self.s.observe(Observation('whole','x',1,1,True))
        for _ in range(8): self.s.observe(Observation('whole','x',1,4,True))
        self.assertIsNone(self.s.bounds('x','whole',1))
    def test_invalid(self):
        with self.assertRaises(ValueError): self.s.observe(Observation('whole','x',1,float('nan'),True))
if __name__=='__main__': unittest.main()
