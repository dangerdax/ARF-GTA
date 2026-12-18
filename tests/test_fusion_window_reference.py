import json
import random
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fusion_release.access import new_token,token_digest
from fusion_release.chunks import BLOCK,build,file_sha
from fusion_release.client import HTTPS,download,RangeUnsupported
from fusion_release.metadata import canonical,digest,sign,verify,IntegrityError,key_id
from fusion_release.segments import WINDOW
from fusion_release.server import Server
from fusion_release.store import publish
from fusion_release.test_support import tls_fixture
from fusion_release.trust import issue

class WindowReferenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build();td=tempfile.TemporaryDirectory();cls.addClassCleanup(td.cleanup);cls.d=Path(td.name)
        cls.root=cls.d/'store';cls.signer=Ed25519PrivateKey.generate();cls.offline=Ed25519PrivateKey.generate()
        cls.policy=issue(cls.offline,'window-test',1,[key_id(cls.signer.public_key())])
        rng=random.Random(83190);cls.base=cls.d/'base';cls.target=cls.d/'target'
        with cls.base.open('wb') as old,cls.target.open('wb') as new:
            for i in range(18):
                b=rng.randbytes(WINDOW);old.write(b)
                if i==4:data=rng.randbytes(WINDOW)
                elif i in (0,2,8,16,17):data=b[:BLOCK]+rng.randbytes(8192)+b[BLOCK+8192:]
                else:data=b
                new.write(data)
            new.write(b'nonaligned tail')
        cls.v1=publish(cls.root,cls.base,'window-test',1,cls.signer)
        cls.v4=publish(cls.root,cls.target,'window-test',2,cls.signer,segment_base_release=cls.v1['release_id'])
        cls.v5=publish(cls.root,cls.target,'window-test',2,cls.signer,window_base_release=cls.v1['release_id'])
        assert cls.v4['schema']=='arf-release/4' and cls.v5['schema']=='arf-release/5'
        cls.manifest=cls.root/cls.v5['release_id']/'manifest.json';cls.m=json.loads(cls.manifest.read_bytes())['signed'];cls.info=cls.m['segments']
        cls.full=new_token();cls.target_only=new_token();cls.base_only=new_token();acl=cls.d/'acl'
        def grant(name,token,ids):
            return {'id':name,'token_sha256':token_digest(token),'release_ids':ids,'expires':int(time.time())+3600,'concurrency':2,'requests_per_minute':60000}
        acl.write_bytes(canonical({'schema':'arf-acl/1','generation':1,'clients':[
            grant('full',cls.full,[cls.v1['release_id'],cls.v4['release_id'],cls.v5['release_id']]),
            grant('target',cls.target_only,[cls.v5['release_id']]),grant('base',cls.base_only,[cls.v1['release_id']])]}));acl.chmod(0o600)
        cls.ca,cert,key=tls_fixture(cls.d/'tls')
        cls.server=Server(('127.0.0.1',0),cls.root,None,cert,key,access_file=acl,tcp_nodelay=True)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.origin=f'https://localhost:{cls.server.server_address[1]}'
        cls.addClassCleanup(cls.stop)
    @classmethod
    def stop(cls):cls.server.shutdown();cls.server.server_close();cls.thread.join(3)
    def setUp(self):
        td=tempfile.TemporaryDirectory(dir=self.d);self.addCleanup(td.cleanup);self.t=Path(td.name)
    def get(self,release=None,tag='out',token=None,**kw):
        r=self.v5 if release is None else release
        options={'quota':0,'previous_path':self.base,'strategy':'window-reference','trust_policy':self.policy,
                 'root_public':self.offline.public_key(),'policy_generation':1,'link_mbps':80,'rtt_ms':40}
        options.update(kw)
        return download(self.origin,token or self.full,self.ca,self.signer.public_key(),r['release_id'],r['sha256'],'window-test',r['version'],self.t/tag,self.t/(tag+'-state'),**options)
    def assert_output(self,tag='out'):self.assertEqual(file_sha(self.t/tag),self.v5['sha256'])
    def damaged(self,offsets=(0,WINDOW)):
        local=self.t/'damaged';shutil.copyfile(self.base,local)
        with local.open('r+b') as f:
            for off in offsets:
                f.seek(off);b=f.read(1);f.seek(off);f.write(bytes([b[0]^1]))
        return local
    def test_exact_and_no_global_preflight(self):
        with patch('fusion_release.segments.base_matches',side_effect=AssertionError('global preflight called')):
            a=self.get();self.assert_output()
        b=self.get(tag='strict',strategy='segmented-reference');self.assert_output('strict')
        self.assertEqual(a['http_body_bytes'],b['http_body_bytes'])
        self.assertEqual(a['decision']['segments']['base_check_ns'],0)
        self.assertEqual(a['decision']['segments']['fallback_windows'],0)
        self.assertEqual(a['reused_bytes']+a['downloaded_bytes'],self.v5['size'])
    def test_wrong_patch_and_copy_window_get_raw_before_patch(self):
        local=self.damaged();length=self.info['rows'][0][3];orig=HTTPS.range;requests=[]
        def checked(net,path,off,n,size,pin,endpoint='artifact'):
            requests.append((endpoint,off,n))
            if endpoint=='pack-segments':self.assertGreaterEqual(off,length)
            return orig(net,path,off,n,size,pin,endpoint)
        with patch.object(HTTPS,'range',checked):a=self.get(previous_path=local)
        self.assert_output();self.assertEqual(a['decision']['segments']['fallback_windows'],2)
        self.assertEqual(a['decision']['segments']['fallback_bytes'],2*WINDOW)
        self.assertIn(('artifact',0,2*WINDOW),requests)
    def test_truncated_and_missing_prior(self):
        local=self.t/'short'
        with self.base.open('rb') as src:local.write_bytes(src.read(2*WINDOW+100))
        a=self.get(previous_path=local);self.assert_output()
        self.assertGreater(a['decision']['segments']['fallback_windows'],0)
        b=self.get(tag='cold',previous_path=None);self.assert_output('cold')
        self.assertGreater(b['decision']['segments']['fallback_windows'],a['decision']['segments']['fallback_windows'])
        self.assertEqual(b['decision']['segments']['base_window_read_bytes'],0)
    def test_resume_corrupt_staged_window(self):
        with self.assertRaises(InterruptedError):self.get(stop_after_batches=1)
        self.assertFalse((self.t/'out').exists())
        part=next(self.t.glob('.arf-part-*'))
        with part.open('r+b') as f:f.seek(WINDOW);f.write(b'X')
        a=self.get();self.assert_output()
        self.assertGreater(a['decision']['segments']['durable_windows'],0)
        self.assertLess(a['http_body_bytes'],self.manifest.stat().st_size+self.info['size'])
    def test_raw_fallback_corruption_and_range_failure(self):
        local=self.damaged((0,));orig=HTTPS.range
        def corrupt(net,path,off,n,size,pin,endpoint='artifact'):
            raw=orig(net,path,off,n,size,pin,endpoint)
            if endpoint=='artifact':return bytes([raw[0]^1])+raw[1:]
            return raw
        with patch.object(HTTPS,'range',corrupt),patch.object(HTTPS,'whole',side_effect=AssertionError('downgrade')):
            with self.assertRaises(IntegrityError):self.get(previous_path=local)
        self.assertFalse((self.t/'out').exists())
        with patch.object(HTTPS,'range',side_effect=RangeUnsupported),patch.object(HTTPS,'whole',side_effect=AssertionError('downgrade')):
            with self.assertRaises(IntegrityError):self.get(previous_path=local)
        self.get(previous_path=local);self.assert_output()
    def test_patch_tamper_denial_and_no_downgrade(self):
        pack=self.manifest.parent/'pack-segments';b=pack.read_bytes();pack.write_bytes(bytes([b[0]^1])+b[1:])
        orig=HTTPS.range
        def checked(net,path,off,n,size,pin,endpoint='artifact'):
            self.assertEqual(endpoint,'pack-segments')
            return orig(net,path,off,n,size,pin,endpoint)
        try:
            with patch.object(HTTPS,'range',checked),patch.object(HTTPS,'whole',side_effect=AssertionError('downgrade')):
                with self.assertRaises(IntegrityError):self.get()
                self.assertFalse((self.t/'out').exists())
        finally:pack.write_bytes(b)
        with patch.object(HTTPS,'range',checked),patch.object(HTTPS,'whole',side_effect=AssertionError('downgrade')):
            for token in (self.target_only,self.base_only,new_token()):
                with self.assertRaises(IntegrityError):self.get(token=token)
                self.assertFalse((self.t/'out').exists())
        self.get(token=self.target_only,strategy='whole');self.assert_output()
    def test_mutation_after_read_does_not_change_verified_immutable_buffer(self):
        local=self.t/'mutable';shutil.copyfile(self.base,local);orig=HTTPS.range;changed=[]
        def mutate(net,path,off,n,size,pin,endpoint='artifact'):
            if endpoint=='pack-segments' and not changed:
                # Pending dictionaries already captured and verified; mutate disk.
                with local.open('r+b') as f:
                    f.seek(0);f.write(b'new!')
                changed.append(True)
            return orig(net,path,off,n,size,pin,endpoint)
        with patch.object(HTTPS,'range',mutate):a=self.get(previous_path=local)
        self.assert_output();self.assertTrue(changed)
        self.assertEqual(a['decision']['segments']['fallback_windows'],0)
    def test_release4_compatibility_and_release5_validation(self):
        with self.assertRaises(ValueError):self.get(self.v4)
        self.get(self.v4,tag='legacy',strategy='segmented-reference');self.assert_output('legacy')
        for mut in (lambda s:s.update(base_version=2),lambda s:s['rows'][0].__setitem__(3,WINDOW+1),
                    lambda s:s['rows'][1].__setitem__(2,'0'*64),lambda s:s['rows'].pop()):
            doc=json.loads(canonical(self.m));mut(doc['segments'])
            with self.assertRaises(IntegrityError):verify(sign(doc,self.signer),self.signer.public_key(),digest(canonical(doc)),self.v5['sha256'],'window-test',2)
    def test_guard_uses_uncertainty_not_a_header_bandwidth_estimate(self):
        from fusion_release.policy import Candidate,guard_windows,CPU_REBUILD,CPU_DECODE
        size=24*BLOCK;win=Candidate('window-reference',16000,1,12*BLOCK,0,{}, {},12*BLOCK)
        whole=Candidate('whole',size,1,size,0,{}, {});fixed=Candidate('fixed',BLOCK,3,BLOCK,0,{}, {})
        options=[whole,fixed,win];params=(100,20,CPU_REBUILD,CPU_DECODE)
        chosen,detail=guard_windows(win,options,size,params,22_000_000)
        self.assertNotEqual(chosen.name,'window-reference');self.assertGreater(detail['fast_stress_ratio'],1.05)
        chosen,detail=guard_windows(win,options,size,(80,40,CPU_REBUILD,CPU_DECODE),45_000_000)
        self.assertEqual(chosen.name,'window-reference')
