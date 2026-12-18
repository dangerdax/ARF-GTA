import json
import random
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fusion_release.access import new_token,token_digest
from fusion_release.chunks import BLOCK,build,sha
from fusion_release.client import HTTPS,download,RangeUnsupported,TransportError
from fusion_release.metadata import canonical,digest,sign,verify,IntegrityError,key_id
from fusion_release.segments import WINDOW,groups
from fusion_release.server import Server
from fusion_release.store import publish
from fusion_release.test_support import tls_fixture
from fusion_release.trust import issue

class SegmentsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build();td=tempfile.TemporaryDirectory();cls.addClassCleanup(td.cleanup);cls.d=Path(td.name)
        cls.root=cls.d/'store';cls.signer=Ed25519PrivateKey.generate();cls.offline=Ed25519PrivateKey.generate()
        cls.policy=issue(cls.offline,'seg-test',1,[key_id(cls.signer.public_key())])
        rng=random.Random(180133);cls.base=cls.d/'base';cls.target=cls.d/'target'
        # 18 rows, first/last groups contain patches, copies, one independent.
        with cls.base.open('wb') as old,cls.target.open('wb') as new:
            for i in range(18):
                b=rng.randbytes(WINDOW);old.write(b)
                if i==4:data=rng.randbytes(WINDOW)
                elif i in (0,2,8,16,17):data=b[:BLOCK]+rng.randbytes(8192)+b[BLOCK+8192:]
                else:data=b
                new.write(data)
            new.write(b'nonaligned tail')
        cls.v1=publish(cls.root,cls.base,'seg-test',1,cls.signer)
        cls.v2=publish(cls.root,cls.target,'seg-test',2,cls.signer,segment_base_release=cls.v1['release_id'])
        assert cls.v2['schema']=='arf-release/4',cls.v2
        cls.manifest=cls.root/cls.v2['release_id']/'manifest.json';cls.m=json.loads(cls.manifest.read_bytes())['signed'];cls.info=cls.m['segments']
        cls.full=new_token();cls.target_only=new_token();cls.base_only=new_token()
        cls.acl=cls.d/'acl'
        cls.write_acl(1,[cls.v1['release_id'],cls.v2['release_id']])
        cls.ca,cert,key=tls_fixture(cls.d/'tls')
        cls.server=Server(('127.0.0.1',0),cls.root,None,cert,key,access_file=cls.acl,tcp_nodelay=True)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.origin=f'https://localhost:{cls.server.server_address[1]}'
        cls.addClassCleanup(cls.stop)
    @classmethod
    def write_acl(cls,generation,full_ids):
        def grant(name,token,ids):
            return {'id':name,'token_sha256':token_digest(token),'release_ids':ids,'expires':int(time.time())+3600,'concurrency':2,'requests_per_minute':60000}
        cls.acl.write_bytes(canonical({'schema':'arf-acl/1','generation':generation,'clients':[
            grant('full',cls.full,full_ids),grant('target',cls.target_only,[cls.v2['release_id']]),grant('base',cls.base_only,[cls.v1['release_id']])]}));cls.acl.chmod(0o600)
    @classmethod
    def stop(cls):cls.server.shutdown();cls.server.server_close();cls.thread.join(3)
    def setUp(self):
        td=tempfile.TemporaryDirectory(dir=self.d);self.addCleanup(td.cleanup);self.t=Path(td.name)
    def get(self,release=None,tag='out',token=None,**kw):
        r=self.v2 if release is None else release
        options={'quota':0,'previous_path':self.base,'strategy':'segmented-reference','trust_policy':self.policy,
            'root_public':self.offline.public_key(),'policy_generation':1,'link_mbps':80,'rtt_ms':40}
        options.update(kw)
        return download(self.origin,token or self.full,self.ca,self.signer.public_key(),r['release_id'],r['sha256'],'seg-test',r['version'],self.t/tag,self.t/(tag+'-state'),**options)
    def assert_output(self,tag='out'):
        from fusion_release.chunks import file_sha
        self.assertEqual(file_sha(self.t/tag),self.v2['sha256'])
    def test_mixed_exact_and_batched(self):
        self.assertEqual(set(x[0] for x in self.info['rows']),{'copy','patch','independent'})
        stats=self.get();self.assert_output()
        self.assertEqual(stats['layout'],'segmented-reference');self.assertEqual(stats['http_body_bytes'],self.manifest.stat().st_size+self.info['size'])
        self.assertEqual(stats['requests'],1+sum(bool(n) for _,n,_ in groups(self.info,self.v2['size'],set())))
        self.assertEqual(stats['reused_bytes']+stats['downloaded_bytes'],self.v2['size'])
        self.assertGreater(stats['reused_bytes'],0)
    def test_interruption_resume_revalidates_partial_and_saves_bytes(self):
        with self.assertRaises(InterruptedError):self.get(stop_after_batches=1)
        self.assertFalse((self.t/'out').exists())
        part=next(self.t.glob('.arf-part-*'))
        # First batch is durable; corrupt one copy window, then ensure it is rebuilt.
        with part.open('r+b') as f:f.seek(WINDOW);f.write(b'X')
        stats=self.get();self.assert_output()
        self.assertGreater(stats['decision']['segments']['durable_windows'],0)
        self.assertLess(stats['http_body_bytes'],self.manifest.stat().st_size+self.info['size'])
    def test_bad_base_never_requests_patch_and_auto_safe(self):
        wrong=self.t/'bad';wrong.write_bytes(b'\0'*self.v1['size'])
        with patch.object(HTTPS,'range',wraps=None,side_effect=AssertionError('unexpected range')):
            with self.assertRaises(ValueError):self.get(previous_path=wrong)
        # Auto may use independent whole or verified range; never the patch.
        orig=HTTPS.range
        def checked(net,*a,**kw):
            assert (a[5] if len(a)>5 else kw.get('endpoint'))!='pack-segments'
            return orig(net,*a,**kw)
        with patch.object(HTTPS,'range',checked):
            r=self.get(previous_path=wrong,strategy='auto');self.assertNotEqual(r['layout'],'segmented-reference')
        self.assert_output()
    def test_acl_dual_scope_no_downgrade(self):
        for token in (self.target_only,self.base_only,new_token()):
            with self.assertRaises(IntegrityError):self.get(token=token)
            self.assertFalse((self.t/'out').exists())
        self.get(token=self.target_only,strategy='whole');self.assert_output()
    def test_pack_exact_range_pin(self):
        net=HTTPS(self.origin,self.full,self.ca)
        path='/v1/releases/'+self.v2['release_id']+'/pack-segments'
        try:
            for headers,status in [({},412),({'If-Match':'"'+self.info['sha256']+'"'},416),
                ({'If-Match':'"'+'0'*64+'"','Range':'bytes=0-3'},412)]:
                r=net.request(path,headers);self.assertEqual(r.status,status);r.read();net.close()
            got=net.range('/v1/releases/'+self.v2['release_id'],0,20,self.info['size'],self.info['sha256'],'pack-segments')
            self.assertEqual(got,(self.manifest.parent/'pack-segments').read_bytes()[:20])
        finally:net.close()
    def test_corrupt_pack_and_unsupported_range_fail_closed(self):
        pack=self.manifest.parent/'pack-segments';data=pack.read_bytes();pack.write_bytes(bytes([data[0]^1])+data[1:])
        try:
            with patch.object(HTTPS,'whole',side_effect=AssertionError('downgrade')):
                with self.assertRaises(IntegrityError):self.get()
                self.assertFalse((self.t/'out').exists())
        finally:pack.write_bytes(data)
        with patch.object(HTTPS,'range',side_effect=RangeUnsupported),patch.object(HTTPS,'whole',side_effect=AssertionError('downgrade')):
            with self.assertRaises(IntegrityError):self.get()
        self.get();self.assert_output()
    def test_manifest_adversarial_rows(self):
        mutations=[lambda s:s.update(base_version=2),lambda s:s.update(base_size=True),lambda s:s.update(base_release='x'),
            lambda s:s.update(size=s['size']+1),lambda s:s['rows'].pop(),lambda s:s['rows'][0].__setitem__(3,WINDOW+1),
            lambda s:s['rows'][1].__setitem__(2,'0'*64),lambda s:s['rows'][0].__setitem__(4,None),
            lambda s:s['rows'][0].__setitem__(0,'mystery'),lambda s:s['rows'][0].__setitem__(3,True)]
        for mut in mutations:
            m=json.loads(canonical(self.m));mut(m['segments'])
            with self.assertRaises(IntegrityError):verify(sign(m,self.signer),self.signer.public_key(),digest(canonical(m)),self.v2['sha256'],'seg-test',2)
    def test_provenance_publisher_requires_matching_signer_project_older(self):
        for project,version,signer in [('other',3,self.signer),('seg-test',1,self.signer),('seg-test',3,Ed25519PrivateKey.generate())]:
            with self.assertRaises((IntegrityError,ValueError)):publish(self.root,self.target,project,version,signer,segment_base_release=self.v1['release_id'])
        with self.assertRaises(FileNotFoundError):publish(self.root,self.target,'seg-test',3,self.signer,segment_base_release='0'*64)
    def test_no_reference_and_monotonic_acceptance(self):
        stats=self.get(strategy='auto',allow_reference=False);self.assertNotEqual(stats['layout'],'segmented-reference');self.assert_output()
        with self.assertRaises(IntegrityError):self.get(self.v1,strategy='whole')
        self.assert_output()
    def test_same_size_base_mutated_after_preflight(self):
        # Verify then mutate source before first range; per-window validation must reject.
        from fusion_release.segments import base_matches
        import shutil
        local=self.t/'mutating';shutil.copyfile(self.base,local)
        def mutate(f,info):
            self.assertTrue(base_matches(f,info))
            with local.open('r+b') as out:out.write(b'bad!')
            return True
        with patch('fusion_release.segments.base_matches',mutate):
            with self.assertRaises(IntegrityError):self.get(previous_path=local)
        self.assertFalse((self.t/'out').exists())
    def test_revoke_base_while_target_remains_granted(self):
        self.write_acl(2,[self.v2['release_id']])
        try:
            with self.assertRaises(IntegrityError):self.get()
            self.assertFalse((self.t/'out').exists())
            self.get(strategy='whole');self.assert_output()
        finally:self.write_acl(3,[self.v1['release_id'],self.v2['release_id']])
    def test_corruption_keeps_installed_old_release(self):
        self.get(self.v1,strategy='whole',previous_path=None)
        pack=self.manifest.parent/'pack-segments';data=pack.read_bytes();pack.write_bytes(bytes([data[0]^1])+data[1:])
        try:
            with self.assertRaises(IntegrityError):self.get(previous_path=None)
            from fusion_release.chunks import file_sha
            self.assertEqual(file_sha(self.t/'out'),self.v1['sha256'])
        finally:pack.write_bytes(data)
        self.get(previous_path=None);self.assert_output()
    def test_policy_fast_stress_rejects_speculative_segments_only(self):
        from fusion_release.policy import Candidate,guard_segments,CPU_REBUILD,CPU_DECODE
        size=16*BLOCK
        conventional=Candidate('fixed',3*BLOCK,3,3*BLOCK,0,{}, {})
        whole=Candidate('whole',size,1,size,0,{}, {})
        seg=Candidate('segmented-reference',50000,1,12*BLOCK,0,{}, {},12*BLOCK,size)
        opts=[whole,conventional,seg];params=(100,20,CPU_REBUILD,CPU_DECODE)
        selected,detail=guard_segments(seg,opts,size,params,2_000_000)
        self.assertNotEqual(selected.name,'segmented-reference');self.assertGreater(detail['fast_stress_ratio'],1.05)
        selected,detail=guard_segments(seg,opts,size,params,40_000_000)
        self.assertIs(selected,seg);self.assertIsNone(detail)
