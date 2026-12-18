import importlib.util
import json
import random
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HAS=all(importlib.util.find_spec(x) is not None for x in ('cryptography','zstandard'))
if HAS:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from fusion_release.access import new_token,token_digest
    from fusion_release.chunks import BLOCK,MAX_REFERENCE,build,sha
    from fusion_release.client import HTTPS,download,TransportError
    from fusion_release.metadata import canonical,sign,digest,verify,IntegrityError,key_id
    from fusion_release.reference import decode_reference
    from fusion_release.server import Handler,Server
    from fusion_release.store import publish
    from fusion_release.test_support import tls_fixture
    from fusion_release.trust import issue

@unittest.skipUnless(HAS,'release signing/compression dependencies unavailable')
class ReferenceDeliveryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):build()
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);self.d=Path(td.name)
        self.root=self.d/'store';self.signer=Ed25519PrivateKey.generate();self.offline=Ed25519PrivateKey.generate()
        self.policy=issue(self.offline,'ref-test',1,[key_id(self.signer.public_key())])
        rng=random.Random(62831);self.old=rng.randbytes(4*BLOCK);target=bytearray(self.old)
        for off in (BLOCK,2*BLOCK,3*BLOCK):target[off:off+8192]=rng.randbytes(8192)
        self.new=bytes(target);self.base=self.d/'base';self.base.write_bytes(self.old)
        src=self.d/'target';src.write_bytes(self.new)
        self.v1=publish(self.root,self.base,'ref-test',1,self.signer)
        self.v2=publish(self.root,src,'ref-test',2,self.signer,reference_base=self.base)
        self.assertEqual(self.v2['schema'],'arf-release/3')
        self.manifest=self.root/self.v2['release_id']/'manifest.json'
        self.m=json.loads(self.manifest.read_bytes())['signed'];self.ref=self.m['reference']
        self.token=new_token();self.limited=new_token();acl=self.d/'acl'
        def grant(name,token,ids):
            return {'id':name,'token_sha256':token_digest(token),'release_ids':ids,
                    'expires':int(time.time())+600,'concurrency':2,'requests_per_minute':600}
        acl.write_bytes(canonical({'schema':'arf-acl/1','generation':1,'clients':[
            grant('full',self.token,[self.v1['release_id'],self.v2['release_id']]),
            grant('limited',self.limited,[self.v1['release_id']])]}));acl.chmod(0o600)
        self.ca,cert,key=tls_fixture(self.d/'tls')
        self.server=Server(('127.0.0.1',0),self.root,None,cert,key,access_file=acl)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.origin=f'https://localhost:{self.server.server_address[1]}'
        self.addCleanup(self.stop)
    def stop(self):
        self.server.shutdown();self.server.server_close();self.thread.join(3)
    def fetch(self,info=None,tag='a',**kw):
        r=self.v2 if info is None else info
        options={'quota':0,'trust_policy':self.policy,'root_public':self.offline.public_key(),'policy_generation':1,'link_mbps':25,'rtt_ms':60}
        options.update(kw)
        return download(self.origin,self.token,self.ca,self.signer.public_key(),r['release_id'],r['sha256'],'ref-test',r['version'],self.d/('out-'+tag),self.d/('state-'+tag),**options)
    def test_verified_signed_update_and_old_release_denial(self):
        self.fetch(self.v1)
        stats=self.fetch(learn=True)
        self.assertEqual(stats['layout'],'reference-zstd')
        self.assertEqual(stats['requests'],2)
        self.assertEqual(stats['http_body_bytes'],self.manifest.stat().st_size+self.ref['size'])
        self.assertEqual((self.d/'out-a').read_bytes(),self.new)
        self.assertTrue(stats['decision']['reference']['eligible'])
        with self.assertRaises(IntegrityError):self.fetch(self.v1)
        self.assertEqual((self.d/'out-a').read_bytes(),self.new)
    def test_reference_forced_with_separate_prior_and_disabled_auto(self):
        result=self.fetch(tag='b',previous_path=self.base,strategy='reference-zstd')
        self.assertEqual(result['layout'],'reference-zstd')
        self.assertEqual((self.d/'out-b').read_bytes(),self.new)
        result=self.fetch(tag='c',previous_path=self.base,allow_reference=False)
        self.assertNotEqual(result['layout'],'reference-zstd')
        self.assertEqual((self.d/'out-c').read_bytes(),self.new)
        with self.assertRaises(ValueError):self.fetch(tag='x',strategy='reference-zstd',allow_reference=False,previous_path=self.base)
    def test_missing_or_tampered_base_only_pretransfer_fallback(self):
        with patch.object(HTTPS,'reference',side_effect=AssertionError('ineligible reference requested')):
            with self.assertRaises(ValueError):self.fetch(strategy='reference-zstd',tag='no-base')
            stats=self.fetch(tag='cold');self.assertNotEqual(stats['layout'],'reference-zstd')
            self.assertEqual((self.d/'out-cold').read_bytes(),self.new)
            out=self.d/'out-tamper';bad=b'x'+self.old[1:];out.write_bytes(bad)
            with self.assertRaises(ValueError):self.fetch(strategy='reference-zstd',tag='tamper')
            self.assertEqual(out.read_bytes(),bad)
            stats=self.fetch(tag='tamper');self.assertNotEqual(stats['layout'],'reference-zstd')
            self.assertEqual(out.read_bytes(),self.new)
    def test_corrupt_patch_fails_closed_and_preserves_prior(self):
        self.fetch(self.v1)
        f=self.manifest.parent/'pack-reference';raw=f.read_bytes();f.write_bytes(bytes([raw[0]^1])+raw[1:])
        with patch.object(HTTPS,'whole',side_effect=AssertionError('must not fall back')):
            with self.assertRaises(IntegrityError):self.fetch(learn=True)
        self.assertEqual((self.d/'out-a').read_bytes(),self.old)
        f.write_bytes(raw)
        self.assertEqual(self.fetch()['layout'],'reference-zstd')
        self.assertEqual((self.d/'out-a').read_bytes(),self.new)
    def test_patch_endpoint_requires_release_acl_and_exact_pin(self):
        path='/v1/releases/'+self.v2['release_id']+'/pack-reference'
        pin='"'+self.ref['sha256']+'"'
        def status(token,headers):
            net=HTTPS(self.origin,token,self.ca)
            try:
                response=net.request(path,headers);payload=response.read()
                return response.status,payload
            finally:net.close()
        self.assertEqual(status(self.limited,{'If-Match':pin}),(404,b''))
        self.assertEqual(status(new_token(),{'If-Match':pin}),(401,b''))
        self.assertEqual(status(self.token,{}),(412,b''))
        self.assertEqual(status(self.token,{'If-Match':'"'+('0'*64)+'"'}),(412,b''))
        self.assertEqual(status(self.token,{'If-Match':pin,'Range':'bytes=0-2'}),(416,b''))
        code,payload=status(self.token,{'If-Match':pin})
        self.assertEqual(code,200);self.assertEqual(sha(payload),self.ref['sha256'])
    def test_signed_metadata_bounds_and_prohibition_of_unknown_reference_fields(self):
        for key,value in [('base_size',MAX_REFERENCE+1),('base_size',True),('size',self.m['size']),('base_sha256','bad'),('sha256','bad'),('extra',1),('base_sha256',self.m['sha256'])]:
            m=json.loads(canonical(self.m));m['reference'][key]=value
            envelope=sign(m,self.signer)
            with self.assertRaises(IntegrityError):verify(envelope,self.signer.public_key(),digest(canonical(m)),self.v2['sha256'],'ref-test',2)
    def test_reference_frame_trailing_wrong_base_wrong_target_pin(self):
        raw=(self.manifest.parent/'pack-reference').read_bytes()
        self.assertEqual(decode_reference(self.old,raw,self.ref,len(self.new),sha(self.new)),self.new)
        trailing=raw+b'junk';info={**self.ref,'size':len(trailing),'sha256':sha(trailing)}
        with self.assertRaises(IntegrityError):decode_reference(self.old,trailing,info,len(self.new),sha(self.new))
        with self.assertRaises(IntegrityError):decode_reference(b'x'+self.old[1:],raw,self.ref,len(self.new),sha(self.new))
        with self.assertRaises(IntegrityError):decode_reference(self.old,raw,self.ref,len(self.new),'0'*64)
    def test_truncated_reference_retries_without_downgrade(self):
        self.fetch(self.v1)
        original=Handler.serve_release;attempts=[]
        def broken(handler,release,kind):
            if kind!='pack-reference':return original(handler,release,kind)
            attempts.append(release);handler.send_response(200);handler.send_header('ETag','"'+self.ref['sha256']+'"')
            handler.send_header('Content-Length',str(self.ref['size']));handler.send_header('Connection','close');handler.end_headers()
            handler.wfile.write(b'x');handler.close_connection=True
        with patch.object(Handler,'serve_release',broken),patch.object(HTTPS,'whole',side_effect=AssertionError('forbidden fallback')):
            with self.assertRaises(TransportError):self.fetch()
        self.assertEqual(len(attempts),3)
        self.assertEqual((self.d/'out-a').read_bytes(),self.old)
        self.assertEqual(self.fetch()['layout'],'reference-zstd')
    def test_publication_prunes_unprofitable_and_oversize_reference(self):
        tiny=self.d/'tiny';tiny.write_bytes(b'a'*(2*BLOCK))
        info=publish(self.root,tiny,'ref-test',3,self.signer,reference_base=self.base)
        self.assertEqual(info['schema'],'arf-release/2')
        self.assertEqual(info['reference_size'],0)
        big=self.d/'big'
        with big.open('wb') as f:f.truncate(MAX_REFERENCE+1)
        info=publish(self.root,big,'ref-test',4,self.signer,reference_base=self.base)
        self.assertEqual(info['reference_status'],'target-above-reference-limit')
        self.assertEqual(info['schema'],'arf-release/2')
        info=publish(self.root,self.base,'ref-test',5,self.signer,reference_base=self.base)
        self.assertEqual(info['reference_status'],'identical-base')
    def test_large_bounded_reference_uses_tuned_search_table(self):
        rng=random.Random(87351);base=rng.randbytes(MAX_REFERENCE)
        target=bytearray(base)
        for i in (1,2,3):
            off=i*MAX_REFERENCE//4;target[off:off+8192]=rng.randbytes(8192)
        basepath=self.d/'large-base';basepath.write_bytes(base)
        src=self.d/'large-target';src.write_bytes(target)
        info=publish(self.root,src,'ref-test',5,self.signer,reference_base=basepath)
        self.assertEqual(info['schema'],'arf-release/3')
        self.assertLess(info['reference_size'],MAX_REFERENCE//10)
        m=json.loads((self.root/info['release_id']/'manifest.json').read_bytes())['signed']
        encoded=(self.root/info['release_id']/'pack-reference').read_bytes()
        self.assertEqual(decode_reference(base,encoded,m['reference'],MAX_REFERENCE,sha(target)),target)
