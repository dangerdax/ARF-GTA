import importlib.util
import sqlite3
import tempfile
import unittest
from pathlib import Path

HAS=all(importlib.util.find_spec(x) is not None for x in ('cryptography','zstandard'))
if HAS:
    from fusion_release.profile import Measurements,Profiles,scope,inputs,TTL,LIMIT,MIN_BODY
    from fusion_release.policy import CPU_REBUILD,CPU_DECODE
    from fusion_release.chunks import BLOCK

@unittest.skipUnless(HAS,'release compression dependencies unavailable')
class ProfileTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close)
        self.p=Profiles(self.db);self.key=scope('localhost',8443,'root:project')
    def test_measured_rates_scope_and_age(self):
        m=Measurements()
        m.observe(100,10,50_000_000) # tiny body cannot influence body speed
        m.observe(2_000_000,1_000_000_000,30_000_000)
        m.rebuild_bytes=BLOCK;m.rebuild_ns=10_000_000
        m.decode_bytes=BLOCK;m.decode_ns=5_000_000
        self.p.save(self.key,m,100)
        self.assertEqual(self.p.load(self.key,100),[16.,40.,100*BLOCK,200*BLOCK])
        self.assertEqual(self.p.load(scope('localhost',8444,'root:project'),100),[None]*4)
        self.assertEqual(self.p.load(scope('localhost',8443,'root:other'),100),[None]*4)
        self.assertEqual(self.p.load(self.key,100+TTL+1),[None]*4)
        self.assertEqual(self.p.load(self.key,99),[None]*4)
    def test_bounds_and_independent_expiry(self):
        m=Measurements();m.observe(MIN_BODY,1,100_000_000_000)
        self.p.save(self.key,m,100)
        self.assertEqual(self.p.load(self.key,100),[100000.,5000.,None,None])
        m=Measurements();m.decode_bytes=BLOCK;m.decode_ns=10_000_000
        self.p.save(self.key,m,100+TTL)
        self.assertEqual(self.p.load(self.key,101+TTL),[None,None,None,100*BLOCK])
        self.db.execute('UPDATE delivery_profile SET value=-100')
        self.assertEqual(self.p.load(self.key,101+TTL),[None]*4)
        self.assertEqual(inputs([None]*4,100,20),(100,20,CPU_REBUILD,CPU_DECODE))
    def test_bounded_scope_count_and_update(self):
        m=Measurements();m.observe(2_000_000,1_000_000_000,10_000_000)
        for i in range(LIMIT+10):self.p.save(str(i),m,100+i)
        self.assertEqual(self.db.execute('SELECT COUNT(DISTINCT scope) FROM delivery_profile').fetchone()[0],LIMIT)
        self.assertEqual(self.p.load('0',100+LIMIT+10),[None]*4)
        current=str(LIMIT+9);m=Measurements();m.observe(4_000_000,1_000_000_000,30_000_000)
        self.p.save(current,m,100+LIMIT+10)
        self.assertEqual(self.p.load(current,100+LIMIT+10)[:2],[28.,25.])

    def test_manifest_discontinuity_and_network_reset(self):
        from fusion_release.profile import guarded_inputs,link_discontinuity
        m=Measurements();m.observe(2_000_000,8_000_000,1_000_000);m.manifest_header_ns=3_000_000
        m.rebuild_bytes=BLOCK;m.rebuild_ns=10_000_000
        self.p.save(self.key,m,100)
        old=self.p.load(self.key,100,extended=True)
        self.assertEqual(old[4],3.)
        self.assertTrue(link_discontinuity(old,65_000_000))
        self.assertFalse(link_discontinuity(old,10_000_000))
        actual,used,reset=guarded_inputs(old,100,20,65_000_000,indexed=True)
        self.assertTrue(reset);self.assertEqual(actual[:2],(100,20));self.assertEqual(actual[2],CPU_REBUILD)
        fresh=Measurements();fresh.observe(2_000_000,640_000_000,60_000_000)
        fresh.manifest_header_ns=65_000_000
        self.p.save(self.key,fresh,101,reset_network=True)
        self.assertEqual(self.p.load(self.key,101,extended=True),[25.,60.,100*BLOCK,None,65.])
        # A later discontinuity with too little body data must erase stale bandwidth,
        # rather than extending its life via a latency-only observation.
        tiny=Measurements();tiny.observe(100,1,1_000_000);tiny.manifest_header_ns=3_000_000
        self.p.save(self.key,tiny,102,reset_network=True)
        self.assertEqual(self.p.load(self.key,102,extended=True),[None,1.,100*BLOCK,None,3.])
        self.assertFalse(link_discontinuity([100,20,None,None],65_000_000))
        self.assertTrue(link_discontinuity([25,60,None,None,65],3_000_000))

    def test_bandwidth_only_shift_replaces_observation_even_without_latency_signal(self):
        m=Measurements();m.observe(2_000_000,8_000_000,1_000_000)
        self.p.save(self.key,m,100)
        slow=Measurements();slow.observe(2_000_000,640_000_000,1_000_000)
        self.p.save(self.key,slow,101)
        self.assertEqual(self.p.load(self.key,101)[0],25.)
        self.p.save(self.key,m,102)
        self.assertEqual(self.p.load(self.key,102)[0],2000.)

    def test_guard_caps_wire_and_adverse_regret(self):
        from fusion_release.policy import Candidate,cost_at,guarded_selection,select
        size=4*BLOCK;configured=(100,20,CPU_REBUILD,CPU_DECODE);fast=(4000,1,CPU_REBUILD,CPU_DECODE)
        whole=Candidate('whole',size,1,size,0,{}, {})
        cdc=Candidate('cdc-zstd',size//8,1,size//4,0,{}, {},size//2)
        opts=[whole,cdc]
        self.assertEqual(select(opts,lambda c:cost_at(c,size,fast)).name,'whole')
        chosen,detail=guarded_selection(opts,size,fast,configured)
        self.assertEqual(chosen.name,'cdc-zstd')
        self.assertEqual(detail['static_candidate'],'cdc-zstd')
        self.assertTrue(all(x<=1.05 for x in detail['adverse_cost_ratios']))
        # A learned rate may select a faster path if its wire and configured/
        # adverse predicted cost remain bounded versus static.
        same=Candidate('fixed',cdc.wire,1,size//4,0,{}, {})
        chosen,detail=guarded_selection([whole,cdc,same],size,fast,configured)
        self.assertEqual(chosen.name,'fixed')

    def test_advisory_reset_rolls_back_when_joint_transaction_fails(self):
        m=Measurements();m.observe(2_000_000,8_000_000,1_000_000)
        self.p.save(self.key,m,100)
        old=self.p.load(self.key,100,extended=True)
        slow=Measurements();slow.observe(2_000_000,640_000_000,60_000_000)
        with self.assertRaises(RuntimeError):
            with self.db:
                self.p.save(self.key,slow,101,reset_network=True,commit=False)
                raise RuntimeError('simulate failed advisory bundle')
        self.assertEqual(self.p.load(self.key,101,extended=True),old)
