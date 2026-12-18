import importlib.util
import json
import os
from pathlib import Path
import random
import tempfile
import threading
import unittest

HAS=all(importlib.util.find_spec(x) is not None for x in ('cryptography','zstandard'))
if HAS:
    import zstandard as zstd
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from fusion_release.chunks import BLOCK,MAX,build,sha
    from fusion_release.client import download
    from fusion_release.codec import decode_frame,decode_whole
    from fusion_release.metadata import canonical,digest,sign,verify,IntegrityError
    from fusion_release.policy import STRATEGIES
    from fusion_release.store import publish
    from fusion_release.server import Server
    from fusion_release.test_support import tls_fixture

@unittest.skipUnless(HAS,'release compression dependencies unavailable')
class AdaptiveCodecsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):build()
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.d=Path(self.temp.name)
        self.key=Ed25519PrivateKey.generate();self.root=self.d/'store'
        r=random.Random(193);blocks=[]
        for i in range(8):
            blocks.append(r.randbytes(BLOCK//4)+(bytes([65+i])*(BLOCK-BLOCK//4)))
        self.old=b''.join(blocks);self.new=self.old[:3*BLOCK]+b'changed-ARF-1234'+self.old[3*BLOCK:]
        self.src=self.d/'artifact';self.src.write_bytes(self.new)
        self.info=publish(self.root,self.src,'codec-test',2,self.key,compress=True)
        self.meta=self.root/self.info['release_id']/'manifest.json'
        ca,cert,key=tls_fixture(self.d/'tls');self.ca=ca;self.token='codec-integration-token-long-enough-abcdef'
        self.server=Server(('127.0.0.1',0),self.root,self.token,cert,key);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.origin=f'https://localhost:{self.server.server_address[1]}'
        self.addCleanup(self.close_server)
    def close_server(self):
        self.server.shutdown();self.server.server_close();self.thread.join(3)
    def get(self,mode='auto',prior=True,tag='one',**kw):
        out=self.d/('out-'+tag)
        if prior and not out.exists():out.write_bytes(self.old)
        info=self.info
        stats=download(self.origin,self.token,self.ca,self.key.public_key(),info['release_id'],info['sha256'],'codec-test',2,
                       out,self.d/('state-'+tag),quota=0,strategy=mode,**kw)
        return out,stats
    def test_all_modes_exact_same_release(self):
        self.assertEqual(set(self.info['encoded_sizes']),{'fixed','cdc','whole'})
        stats={}
        for mode in (m for m in STRATEGIES if m not in ('reference-zstd','segmented-reference','window-reference')):
            out,row=self.get(mode,tag=mode)
            self.assertEqual(out.read_bytes(),self.new)
            if mode!='auto':self.assertEqual(row['layout'],mode)
            stats[mode]=row
        # Conditional modes must fail rather than fabricate unavailable representations.
        for mode in ('reference-zstd','segmented-reference','window-reference'):
            with self.assertRaises(ValueError):self.get(mode,tag='unavailable-'+mode)
        self.assertLess(stats['whole-zstd']['http_body_bytes'],stats['whole']['http_body_bytes'])
        self.assertLess(stats['cdc-zstd']['http_body_bytes'],stats['whole-zstd']['http_body_bytes'])
    def test_cold_auto_compressed_and_fast_link_hint(self):
        out,stats=self.get('auto',prior=False,tag='cold',link_mbps=20,rtt_ms=60)
        self.assertEqual(stats['layout'],'whole-zstd');self.assertEqual(out.read_bytes(),self.new)
        out,stats=self.get('auto',prior=False,tag='fast',link_mbps=100000,rtt_ms=0)
        self.assertEqual(stats['layout'],'whole');self.assertEqual(out.read_bytes(),self.new)
    def test_verified_previous_inventory_hint_and_corrupt_prior(self):
        previous=self.d/'previous';previous.write_bytes(self.old)
        info=publish(self.root,previous,'codec-test',1,self.key,compress=True)
        out=self.d/'warm';state=self.d/'warmstate'
        def fetch(r,**kw):
            return download(self.origin,self.token,self.ca,self.key.public_key(),r['release_id'],r['sha256'],'codec-test',r['version'],
                out,state,quota=0,link_mbps=30,rtt_ms=40,**kw)
        fetch(info)
        # A same-size prior modification invalidates a hinted chunk's bytes,
        # not the signed release. The client must recover without trusting it.
        with out.open('r+b') as f:f.seek(17);f.write(b'TAMPER')
        stats=fetch(self.info,strategy='cdc-zstd')
        self.assertTrue(stats['decision']['prior_inventory_hint'])
        self.assertEqual(out.read_bytes(),self.new)
    def test_small_whole_compression_skips_prior_scan(self):
        source=self.d/'tiny-compressed';source.write_bytes(b'A'*(4*BLOCK))
        info=publish(self.root,source,'codec-test',4,self.key,compress=True)
        out=self.d/'tiny-out';out.write_bytes(self.old)
        stats=download(self.origin,self.token,self.ca,self.key.public_key(),info['release_id'],info['sha256'],'codec-test',4,
                       out,self.d/'tiny-state',quota=0,link_mbps=80,rtt_ms=40)
        self.assertEqual(stats['layout'],'whole-zstd')
        self.assertEqual({c['strategy'] for c in stats['decision']['candidate_estimates']},{'whole','whole-zstd'})
        self.assertEqual(out.read_bytes(),source.read_bytes())
    def test_opt_in_route_trace_is_advisory_and_exact(self):
        plain,stats=self.get('auto',tag='plain',link_mbps=30,rtt_ms=40)
        out,trace=self.get('auto',tag='trace',link_mbps=30,rtt_ms=40,trace_components=True)
        self.assertEqual(plain.read_bytes(),out.read_bytes())
        self.assertEqual(out.read_bytes(),self.new)
        self.assertEqual(stats['layout'],trace['layout'])
        self.assertNotIn('route_features',stats['decision'])
        self.assertNotIn('route_timing',stats['decision'])
        timing=trace['decision']['route_timing']
        self.assertEqual(timing['schema'],'arf-route-timing/1')
        self.assertTrue(timing['learning_eligible'])
        self.assertEqual(timing['observed'],trace['layout'])
        self.assertEqual(set(timing['stages_ns']),{'init_manifest','planning','execution','verification','installation','advisory'})
        self.assertTrue(all(type(v) is int and v>=0 for v in timing['stages_ns'].values()))
        self.assertEqual(sum(timing['stages_ns'].values()),timing['total_ns'])
        self.assertGreater(timing['total_ns'],0)
        features=trace['decision']['route_features']
        self.assertEqual(features['authorized'],trace['layout'])
        self.assertEqual(features['artifact_bytes'],len(self.new))
        self.assertEqual(set(features['params'][:2]),{30,40})
        self.assertIn(features['authorized'],[c['name'] for c in features['candidates']])
        self.assertTrue(all(set(c)=={'name','wire','requests','raw_network','compressed','base_scan'} for c in features['candidates']))
        _,existing=self.get('auto',tag='trace',trace_components=True)
        self.assertEqual(existing['layout'],'existing')
        self.assertNotIn('decision',existing)
        with self.assertRaises(ValueError):self.get(tag='invalid',trace_components='yes')
    def test_invalid_hints_and_mode(self):
        for value in (float('nan'),float('inf'),0,-1):
            with self.assertRaises(ValueError):self.get(link_mbps=value,tag=str(value))
        with self.assertRaises(ValueError):self.get(mode='bad')
    def test_signed_representation_layout_bounds(self):
        m=json.loads(self.meta.read_bytes())['signed'];m['encodings']['fixed']['lengths'][0]=MAX+1
        raw=sign(m,self.key)
        with self.assertRaises(IntegrityError):verify(raw,self.key.public_key(),digest(canonical(m)),self.info['sha256'],'codec-test',2)
    def test_corrupt_whole_pack_never_replaces(self):
        p=self.meta.parent/'pack-whole'
        with p.open('r+b') as f:f.seek(24);x=f.read(1);f.seek(24);f.write(bytes([x[0]^0x10]))
        with self.assertRaises(IntegrityError):self.get('whole-zstd',tag='bad',trace_components=True)
        self.assertEqual((self.d/'out-bad').read_bytes(),self.old)
    def test_corrupt_range_pack_never_replaces(self):
        # Force an uncached download of the first compressed fixed extent.
        p=self.meta.parent/'pack-fixed'
        with p.open('r+b') as f:f.seek(0);x=f.read(1);f.seek(0);f.write(bytes([x[0]^0x80]))
        with self.assertRaises(IntegrityError):self.get('fixed-zstd',prior=False,tag='bad')
        self.assertFalse((self.d/'out-bad').exists())
    def test_encoded_range_restart_exact(self):
        with self.assertRaises(InterruptedError):self.get('fixed-zstd',tag='resume',stop_after_batches=1,trace_components=True)
        self.assertEqual((self.d/'out-resume').read_bytes(),self.old)
        out,stats=self.get('fixed-zstd',tag='resume')
        self.assertEqual(out.read_bytes(),self.new);self.assertGreater(stats['reused_bytes'],0)
    def test_wrong_frame_size_trailing_and_truncated(self):
        data=b'a'*(BLOCK//4);encoded=zstd.ZstdCompressor().compress(data)
        self.assertEqual(decode_frame(encoded,len(data)),data)
        for attack,expected in [(encoded,len(data)+1),(encoded+b'garbage',len(data)),(encoded[:-1],len(data)),(encoded,MAX+1)]:
            with self.assertRaises(IntegrityError):decode_frame(attack,expected)
        unknown=zstd.ZstdCompressor(write_content_size=False).compress(data)
        with self.assertRaises(IntegrityError):decode_frame(unknown,len(data))
    def test_whole_signed_digest_and_extra_output_bound(self):
        import io
        payload=b'Q'*(2*BLOCK);encoded=zstd.ZstdCompressor().compress(payload)
        for body,expected,hashval in [(encoded,len(payload),'0'*64),(encoded,len(payload)-1,sha(encoded)),
              (encoded+encoded,len(payload),sha(encoded+encoded)),(encoded[:-1],len(payload),sha(encoded[:-1]))]:
            with tempfile.TemporaryFile() as out:
                with self.assertRaises(IntegrityError):decode_whole(io.BytesIO(body).read,{'size':len(body),'sha256':hashval},expected,out)
    def test_minimum_pack_benefit_prunes_weak_representations(self):
        source=self.d/'weak';r=random.Random(201)
        raw=b''.join(r.randbytes(BLOCK-40_000)+bytes(40_000) for _ in range(4));source.write_bytes(raw)
        default=publish(self.root,source,'codec-test',6,self.key,compress=True)
        forced=publish(self.root,source,'codec-test',7,self.key,compress=True,min_savings_pct=1)
        self.assertEqual(default['encoded_sizes'],{})
        self.assertGreater(len(forced['encoded_sizes']),0)
        self.assertFalse(any((self.root/default['release_id']).glob('pack-*')))
    def test_cold_repeated_binary_reuses_without_prior(self):
        source=self.d/'repeat';block=random.Random(525).randbytes(4*BLOCK);source.write_bytes(block*3)
        info=publish(self.root,source,'codec-test',8,self.key,compress=True)
        out=self.d/'repeat-out'
        stats=download(self.origin,self.token,self.ca,self.key.public_key(),info['release_id'],info['sha256'],'codec-test',8,
                       out,self.d/'repeat-state',quota=0,link_mbps=20,rtt_ms=40)
        self.assertIn(stats['layout'],('fixed','cdc','fixed-zstd','cdc-zstd'))
        self.assertLess(stats['downloaded_bytes'],info['size']//2)
        self.assertEqual(out.read_bytes(),source.read_bytes())
    def test_incompressible_publication_does_not_store_pack(self):
        source=self.d/'random';source.write_bytes(random.Random(887).randbytes(2*BLOCK))
        info=publish(self.root,source,'codec-test',3,self.key,compress=True)
        self.assertEqual(info['encoded_sizes'],{})
        self.assertFalse(any((self.root/info['release_id']).glob('pack-*')))
    def test_learning_uses_verified_previous_transfer(self):
        import sqlite3
        previous=self.d/'previous';previous.write_bytes(self.old)
        info=publish(self.root,previous,'codec-test',1,self.key)
        out=self.d/'learning';state=self.d/'learningstate'
        def fetch(r,**kw):
            return download(self.origin,self.token,self.ca,self.key.public_key(),r['release_id'],r['sha256'],'codec-test',r['version'],
                out,state,quota=0,link_mbps=30,rtt_ms=40,learn=True,**kw)
        first=fetch(info,strategy='whole')['decision']['learning_profile']
        self.assertEqual(first['source'],'configured-priors');self.assertTrue(first['persisted'])
        self.assertGreater(first['observed']['qualified_body_bytes'],0)
        second=fetch(self.info,strategy='fixed-zstd')['decision']['learning_profile']
        self.assertIn('body_rate',second['used_measured_metrics'])
        self.assertGreater(second['observed']['rebuild_bytes'],0)
        self.assertGreater(second['observed']['decode_bytes'],0)
        self.assertEqual(out.read_bytes(),self.new)
        # Next verified release consumes both measured hardware rates.
        third_src=self.d/'third';third_src.write_bytes(self.new+b'third')
        third_info=publish(self.root,third_src,'codec-test',3,self.key,compress=True)
        third=fetch(third_info)['decision']['learning_profile']
        self.assertIn('rebuild_rate',third['used_measured_metrics'])
        self.assertIn('decode_rate',third['used_measured_metrics'])
        self.assertEqual(out.read_bytes(),third_src.read_bytes())
        with sqlite3.connect(state/'state.sqlite') as db:
            self.assertEqual(db.execute('SELECT COUNT(DISTINCT scope) FROM delivery_profile').fetchone()[0],1)

    def test_learning_never_trains_on_corruption_or_interruption(self):
        import sqlite3
        with self.assertRaises(InterruptedError):
            self.get('fixed-zstd',tag='faillearn',learn=True,stop_after_batches=1)
        state=self.d/'state-faillearn'/'state.sqlite'
        with sqlite3.connect(state) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM delivery_profile').fetchone()[0],0)
        p=self.meta.parent/'pack-whole'
        with p.open('r+b') as f:f.seek(24);x=f.read(1);f.seek(24);f.write(bytes([x[0]^0x10]))
        with self.assertRaises(IntegrityError):self.get('whole-zstd',tag='faillearn',learn=True)
        with sqlite3.connect(state) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM delivery_profile').fetchone()[0],0)
        self.assertEqual((self.d/'out-faillearn').read_bytes(),self.old)

    def test_disabled_cache_skips_redundant_io_without_skipping_verification(self):
        from unittest.mock import patch
        from fusion_release.cache import State
        with patch.object(State,'get',side_effect=AssertionError('disabled cache get')), \
             patch.object(State,'has',side_effect=AssertionError('disabled cache has')), \
             patch.object(State,'put',side_effect=AssertionError('disabled cache put')):
            out,stats=self.get('fixed-zstd',prior=False,tag='no-cache-work')
            self.assertEqual(out.read_bytes(),self.new)
            self.assertEqual(stats['layout'],'fixed-zstd')

    def test_live_header_change_selects_configured_fallback_after_verified_seed(self):
        import time
        from unittest.mock import patch
        from fusion_release.server import Handler
        previous=self.d/'guard-previous';previous.write_bytes(self.old)
        info=publish(self.root,previous,'codec-test',1,self.key)
        out=self.d/'guard-out';state=self.d/'guard-state'
        def fetch(r,**kw):
            return download(self.origin,self.token,self.ca,self.key.public_key(),r['release_id'],r['sha256'],'codec-test',r['version'],
                out,state,quota=0,link_mbps=30,rtt_ms=40,learn=True,**kw)
        first=fetch(info,strategy='whole')
        self.assertTrue(first['decision']['learning_profile']['persisted'])
        # Inject a known discontinuity beyond the unchanged 3x/30ms threshold.
        # A fixed 120ms was insufficient on hosts with a slow TLS baseline.
        recorded=first['decision']['learning_profile']['observed']['manifest_header_ns']/1e9
        delay=max(.2,3.5*recorded+.05)
        original=Handler.serve_release
        def delayed(handler,release_id,kind):
            if kind=='manifest':time.sleep(delay)
            return original(handler,release_id,kind)
        with patch.object(Handler,'serve_release',delayed):
            result=fetch(self.info)
        self.assertEqual(out.read_bytes(),self.new)
        guard=result['decision']['profile_guard'];self.assertTrue(guard['manifest_change'])
        self.assertEqual(guard['reason'],'manifest-change-fallback')
        self.assertEqual(result['decision']['link_mbps_prior'],30)
        self.assertEqual(result['decision']['rtt_ms_prior'],40)
        self.assertTrue(result['decision']['learning_profile']['persisted'])
