import math
import unittest
from fusion_release.component_recovery import ComponentModel,ComponentRecoverySelector,components,solve
from fusion_release.policy import Candidate,cost_at

class ComponentTests(unittest.TestCase):
    def setUp(self):
        self.size=10_000_000
        self.ref=Candidate('window-reference',500_000,3,self.size,0,{},{},500_000,5_000_000)
        self.whole=Candidate('whole-zstd',4_000_000,1,self.size,0,{},{},self.size)
        self.p=(500,20,350*1048576,600*1048576)
    def plan(self,s,context='ctx'):
        d=s.plan([self.ref,self.whole],self.ref,self.size,self.p,context)
        self.assertEqual(d.authorized,self.ref.name)
        return d
    def test_components_exact_nominal(self):
        for c in (self.ref,self.whole):
            self.assertAlmostEqual(sum(components(c,self.size,self.p)),cost_at(c,self.size,self.p))
        self.assertEqual(solve([[2,0,0],[0,3,0],[0,0,4]],[4,9,16]),[2,3,4])
    def test_learn_resource_components(self):
        m=ComponentModel()
        x=[(.9,.05,.05),(.05,.9,.05),(.05,.05,.9)]
        actual=(3.,1.1,2.)
        for i in range(100):
            w=x[i%3];m.update(w,sum(a*b for a,b in zip(w,actual)),i)
        for w in x:
            self.assertAlmostEqual(m.predict(w),sum(a*b for a,b in zip(w,actual)),delta=.20)
    def test_both_shift_directions(self):
        m=ComponentModel()
        for i in range(60):m.update((1.,0.,0.),1. if i<20 or i>=40 else 4.,i)
        self.assertGreaterEqual(m.changes,2)
        self.assertLess(m.predict((1.,0.,0.)),1.3)
    def test_recovery_global_across_contexts(self):
        s=ComponentRecoverySelector(extra_fraction=1)
        choices=[]
        for i in range(90):
            d=self.plan(s,'ctx'+str(i%9))
            duration=.8 if d.recommended==self.ref.name and i>=20 else dict(d.costs)[d.recommended]
            s.observe(d,d.recommended,duration,True)
            if i>=40:choices.append(d.recommended)
        self.assertGreater(choices.count(self.whole.name),40)
        self.assertLessEqual(len(s.models),2)
    def test_feedback_identity_and_verified(self):
        s=ComponentRecoverySelector();d=self.plan(s)
        with self.assertRaises(RuntimeError):self.plan(s)
        with self.assertRaises(ValueError):s.observe(d,'not-observed',1.,True)
        with self.assertRaises(ValueError):s.observe(d,d.authorized,float('nan'),True)
        self.assertFalse(s.observe(d,d.authorized,1.,False));self.assertFalse(s.models)
        with self.assertRaises(ValueError):s.observe(d,d.authorized,1.,True)
        d=self.plan(s);s.observe(d,d.authorized,1.,True)
        self.assertEqual(set(s.models),{d.authorized})
    def test_traffic_and_probe_budget(self):
        s=ComponentRecoverySelector(extra_fraction=0)
        for i in range(100):
            d=self.plan(s);self.assertEqual(d.recommended,d.authorized)
            s.observe(d,d.recommended,1.,True)
        self.assertEqual(s.extra_bytes,0);self.assertLessEqual(s.probes,s.tick//s.probe_every)
    def test_bounded_models(self):
        s=ComponentRecoverySelector(route_limit=2)
        for i in range(5):
            c=Candidate('route'+str(i),100,1,self.size,0,{},{})
            d=s.plan([c],c,self.size,self.p,'ctx')
            s.observe(d,c.name,2.,True)
        self.assertEqual(len(s.models),2)
    def test_risk_slack_stays_within_authority_budget(self):
        s=ComponentRecoverySelector(extra_fraction=.04,risk_slack=.05)
        for i in range(150):
            d=self.plan(s,'ctx'+str(i%3))
            self.assertEqual(d.authorized,self.ref.name)
            self.assertLessEqual(s.extra_bytes,int(s.raw_bytes*s.extra_fraction))
            self.assertLessEqual(s.probes,s.tick//s.probe_every)
            s.observe(d,d.recommended,dict(d.costs)[d.recommended]*(3 if i>=50 and d.recommended==self.ref.name else 1),True)
        with self.assertRaises(ValueError):ComponentRecoverySelector(risk_slack=.5)
    def test_input_reject_and_finite_bound(self):
        s=ComponentRecoverySelector()
        with self.assertRaises(ValueError):s.plan([self.ref,self.whole],self.ref,0,self.p,'ctx')
        with self.assertRaises(ValueError):s.plan([self.ref,self.whole],self.ref,self.size,(0,20,1,1),'ctx')
        m=ComponentModel()
        for i in range(100):m.update((.4,.3,.3),1e100 if i%2 else 1e-100,i)
        self.assertTrue(all(math.isfinite(v) and .05<=v<=20 for v in m.coefficients))
if __name__=='__main__':unittest.main()
