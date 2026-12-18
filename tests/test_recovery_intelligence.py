import unittest
from fusion_release.policy import Candidate
from fusion_release.recovery_intelligence import RecoverySelector

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.size=10_000_000
        self.a=Candidate('window-reference',500_000,3,self.size,0,{},{},500_000)
        self.b=Candidate('whole-zstd',4_000_000,1,self.size,0,{},{},self.size)
        self.p=(500,20,350*1048576,600*1048576)
    def plan(self,s):
        d=s.plan([self.a,self.b],self.a,self.size,self.p,'ctx')
        self.assertEqual(d.authorized,self.a.name)
        return d
    def test_only_verified_partial_feedback(self):
        s=RecoverySelector()
        d=self.plan(s)
        self.assertFalse(s.observe(d,d.authorized,.5,False))
        self.assertEqual(len(s.models),0)
        with self.assertRaises(ValueError):s.observe(d,d.authorized,.5,True)
        d=self.plan(s)
        with self.assertRaises(ValueError):s.observe(d,'other',.5,True)
        s.observe(d,d.authorized,.5,True)
        self.assertEqual(len(s.models),1)
    def test_change_and_recovery(self):
        s=RecoverySelector(extra_fraction=1)
        choices=[]
        for i in range(90):
            d=self.plan(s)
            actual=.70 if d.recommended==self.a.name and i>=20 else dict(d.costs)[d.recommended]
            s.observe(d,d.recommended,actual,True)
            if i>=40:choices.append(d.recommended)
        self.assertGreater(s.changes,0)
        self.assertGreater(choices.count(self.b.name),30)
    def test_budget_and_authority(self):
        s=RecoverySelector(extra_fraction=0)
        for _ in range(40):
            d=self.plan(s)
            self.assertEqual(d.recommended,self.a.name)
            s.observe(d,d.authorized,1.,True)
        self.assertEqual(s.extra_bytes,0)
    def test_pending_identity_and_invalid(self):
        s=RecoverySelector()
        d=self.plan(s)
        with self.assertRaises(RuntimeError):self.plan(s)
        with self.assertRaises(ValueError):s.observe(d,d.authorized,float('nan'),True)
        s.observe(d,d.authorized,1.,True)
    def test_bounded_model_memory(self):
        s=RecoverySelector(contexts=2)
        for i in range(6):
            d=s.plan([self.a,self.b],self.a,self.size,self.p,str(i))
            s.observe(d,d.authorized,1.,True)
        self.assertEqual(len(s.models),2)

if __name__=='__main__':unittest.main()
