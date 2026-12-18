import unittest
from fusion_release.digital_twin import DigitalTwin,STAGES
from fusion_release.policy import Candidate

P=(80,40,350*1024**2,600*1024**2)
SIZE=8*1024**2
def c(name,wire):
    return Candidate(name,wire,1,SIZE,0,{}, {})
A=c('whole',SIZE);B=c('fixed',SIZE//2)
def timing(route,execution=100_000_000, overhead=10_000_000,eligible=True):
    stages=dict.fromkeys(STAGES,0);stages['execution']=execution;stages['planning']=overhead
    return dict(schema='arf-route-timing/1',observed=route,learning_eligible=eligible,stages_ns=stages,total_ns=sum(stages.values()))
def step(t,route,ns,context='x',verified=True,eligible=True):
    d=t.plan([A,B],route,SIZE,P,context)
    t.observe(d,route.name,timing(route.name,ns,eligible=eligible),verified=verified,auto_plan=True)
    return d

class TwinTests(unittest.TestCase):
    def test_cold_abstains_then_measured_advantage(self):
        t=DigitalTwin()
        self.assertEqual(step(t,A,800_000_000).reason,'insufficient-fresh-evidence')
        for _ in range(8):step(t,A,800_000_000);step(t,B,50_000_000)
        d=t.plan([A,B],A,SIZE,P,'x')
        self.assertEqual(d.authorized,A.name);self.assertEqual(d.recommended,B.name)
        with self.assertRaises(ValueError):t.observe(d,B.name,timing(B.name),verified=True,auto_plan=True)
        self.assertTrue(t.observe(d,A.name,timing(A.name,800_000_000),verified=True,auto_plan=True))
    def test_scope_and_wire_limit(self):
        t=DigitalTwin()
        for _ in range(8):step(t,A,5_000_000);step(t,B,800_000_000)
        self.assertEqual(step(t,B,800_000_000).recommended,B.name)
        self.assertEqual(step(t,A,800_000_000,'other').reason,'insufficient-fresh-evidence')
    def test_shift_quarantines_and_recovers(self):
        t=DigitalTwin()
        for _ in range(8):step(t,A,800_000_000);step(t,B,50_000_000)
        self.assertEqual(step(t,A,800_000_000).recommended,B.name)
        step(t,A,10_000_000)
        self.assertGreater(t.shifts,0)
        self.assertEqual(t.entries,2) # stale alternate invalidated
        self.assertEqual(step(t,A,10_000_000).reason,'insufficient-fresh-evidence')
        for _ in range(8):step(t,A,10_000_000)
        self.assertEqual(step(t,A,10_000_000).recommended,A.name)
    def test_uncertain_unverified_and_fallback_do_not_learn(self):
        t=DigitalTwin()
        for _ in range(6):step(t,A,1,verified=False);step(t,B,1,eligible=False)
        self.assertEqual(t.entries,0)
    def test_bounded_memory_freshness_and_identity(self):
        t=DigitalTwin(4)
        d=t.plan([A,B],A,SIZE,P,'x')
        with self.assertRaises(RuntimeError):t.plan([A,B],A,SIZE,P,'x')
        bad=timing(A.name);bad['total_ns']+=1
        with self.assertRaises(ValueError):t.observe(d,A.name,bad,verified=True,auto_plan=True)
        t.observe(d,A.name,timing(A.name),verified=False,auto_plan=True)
        with self.assertRaises(ValueError):t.observe(d,A.name,timing(A.name),verified=True,auto_plan=True)
        for i in range(50):step(t,A,100000000,str(i))
        self.assertLessEqual(t.entries,4)
        t=DigitalTwin()
        for _ in range(8):step(t,A,800_000_000);step(t,B,50_000_000)
        for _ in range(257):step(t,A,800_000_000,'different')
        self.assertEqual(step(t,A,800_000_000).reason,'insufficient-fresh-evidence')
    def test_forced_calibration_cannot_supply_auto_overhead(self):
        t=DigitalTwin()
        for _ in range(8):
            for c in [A,B]:
                d=t.plan([A,B],c,SIZE,P,'x')
                t.observe(d,c.name,timing(c.name,50_000_000 if c is B else 800_000_000),verified=True,auto_plan=False)
        d=t.plan([A,B],A,SIZE,P,'x')
        self.assertEqual(d.reason,'insufficient-fresh-evidence')
