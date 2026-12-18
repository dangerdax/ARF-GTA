import importlib.util
import json
import os
from pathlib import Path
import random
import tempfile
from threading import Thread
import time
import unittest

HAS=importlib.util.find_spec('cryptography') is not None
if HAS:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from fusion_release.access import AccessPolicy,AccessDenied,new_token,token_digest
    from fusion_release.chunks import build
    from fusion_release.client import HTTPS,download
    from fusion_release.metadata import IntegrityError,key_id,canonical,sign
    from fusion_release.server import Server
    from fusion_release.store import publish
    from fusion_release.test_support import tls_fixture
    from fusion_release.trust import issue,verify_policy

@unittest.skipUnless(HAS,'release signing dependency unavailable')
class BetaSecurityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):build()
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.d=Path(self.temp.name);self.store=self.d/'releases'
        self.root=Ed25519PrivateKey.generate();self.a=Ed25519PrivateKey.generate();self.b=Ed25519PrivateKey.generate()
        self.ca,self.cert,self.key=tls_fixture(self.d/'tls')
        src=self.d/'source';src.write_bytes(random.Random(17).randbytes(2**20+5))
        self.v1=publish(self.store,src,'product',1,self.a)
        src.write_bytes(src.read_bytes()+b'v2');self.v2=publish(self.store,src,'product',2,self.b)
        self.token_a=new_token();self.token_b=new_token();self.acl=self.d/'acl.json'
        self.write_acl(1,[self.grant('a',self.token_a,[self.v1,self.v2]),self.grant('b',self.token_b,[self.v2])])
        self.server=Server(('127.0.0.1',0),self.store,None,self.cert,self.key,access_file=self.acl)
        self.thread=Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.origin=f'https://localhost:{self.server.server_address[1]}'
        self.addCleanup(self.close_server)
    def close_server(self):
        self.server.shutdown();self.server.server_close();self.thread.join(5)
    def grant(self,identity,token,releases,**kw):
        return dict(id=identity,token_sha256=token_digest(token),release_ids=[r['release_id'] for r in releases],
                    expires=kw.get('expires',int(time.time())+600),concurrency=kw.get('concurrency',2),
                    requests_per_minute=kw.get('requests_per_minute',600))
    def write_acl(self,gen,clients):
        tmp=self.d/'acl.next';tmp.write_bytes(canonical(dict(schema='arf-acl/1',generation=gen,clients=clients)))
        tmp.chmod(0o600);os.replace(tmp,self.acl)
    def response(self,token,info,kind='manifest',net=None):
        client=net or HTTPS(self.origin,token,self.ca)
        try:
            r=client.request('/v1/releases/'+info['release_id']+'/'+kind,{'Range':'bytes=0-1'} if kind=='artifact' else {})
            status=r.status;payload=r.read();return status,payload
        finally:
            if net is None:client.close()
    def policy(self,gen,keys):
        return issue(self.root,'product',gen,[key_id(k.public_key()) for k in keys])
    def get(self,info,key,policy,gen,**kw):
        opts=dict(trust_policy=policy,root_public=self.root.public_key(),policy_generation=gen) if policy is not None else {}
        opts.update(kw)
        return download(self.origin,self.token_a,self.ca,key.public_key(),info['release_id'],info['sha256'],'product',info['version'],self.d/'out',self.d/'state',quota=0,**opts)
    def test_cross_principal_denies_manifest_and_artifact(self):
        self.assertEqual(self.response(self.token_a,self.v1)[0],200)
        self.assertEqual(self.response(self.token_b,self.v1), (404,b''))
        self.assertEqual(self.response(self.token_b,self.v1,'artifact'),(404,b''))
        self.assertEqual(self.response(self.token_b,self.v2,'artifact')[0],206)
        self.assertEqual(self.response(new_token(),self.v1),(401,b''))
        fake=dict(release_id='0'*64)
        self.assertEqual(self.response(self.token_b,fake),(404,b''))
    def test_live_credential_rotation_on_keepalive(self):
        net=HTTPS(self.origin,self.token_a,self.ca)
        try:
            self.assertEqual(self.response(self.token_a,self.v1,net=net)[0],200)
            replacement=new_token()
            self.write_acl(2,[self.grant('a',replacement,[self.v1])])
            self.assertEqual(self.response(self.token_a,self.v1,net=net),(401,b''))
            self.assertEqual(self.response(replacement,self.v1)[0],200)
            self.assertEqual(self.response(replacement,self.v2),(404,b''))
            self.write_acl(1,[self.grant('a',self.token_a,[self.v1])])
            self.assertEqual(self.response(self.token_a,self.v1),(503,b''))
        finally:net.close()
    def test_acl_expiry_malformed_and_conflict(self):
        self.write_acl(2,[self.grant('a',self.token_a,[self.v1],expires=int(time.time())-1)])
        self.assertEqual(self.response(self.token_a,self.v1),(401,b''))
        self.write_acl(2,[self.grant('a',self.token_a,[self.v1])])
        self.assertEqual(self.response(self.token_a,self.v1),(503,b''))
        self.acl.write_text('{"schema":"bad"}')
        self.assertEqual(self.response(self.token_a,self.v1),(503,b''))
        self.write_acl(3,[self.grant('a',self.token_a,[self.v1])])
        self.assertEqual(self.response(self.token_a,self.v1)[0],200)
    def test_rate_limit_and_concurrency(self):
        self.write_acl(2,[self.grant('a',self.token_a,[self.v1],requests_per_minute=1,concurrency=1)])
        self.assertEqual(self.response(self.token_a,self.v1)[0],200)
        self.assertEqual(self.response(self.token_a,self.v1),(429,b''))
        self.write_acl(3,[self.grant('b',self.token_b,[self.v2],concurrency=1)])
        policy=AccessPolicy(self.acl)
        with policy.admit('Bearer '+self.token_b,self.v2['release_id']):
            with self.assertRaises(AccessDenied) as denied:
                with policy.admit('Bearer '+self.token_b,self.v2['release_id']):pass
            self.assertEqual(denied.exception.status,429)
        with policy.admit('Bearer '+self.token_b,self.v2['release_id']):pass
    def test_root_rotation_revocation_and_monotonic_version(self):
        p1=self.policy(1,[self.a]);p2=self.policy(2,[self.b])
        self.get(self.v1,self.a,p1,1)
        self.get(self.v2,self.b,p2,2)
        saved=(self.d/'out').read_bytes()
        # Higher-generation policy allowing the old key still cannot restore an older artifact.
        p3=self.policy(3,[self.a,self.b])
        with self.assertRaises(IntegrityError):self.get(self.v1,self.a,p3,3)
        with self.assertRaises(IntegrityError):self.get(self.v2,self.b,p2,2)
        p4=self.policy(4,[])  # offline-root emergency deny-all
        with self.assertRaises(IntegrityError):self.get(self.v2,self.b,p4,4)
        with self.assertRaises(IntegrityError):self.get(self.v2,self.b,p3,3)
        self.assertEqual((self.d/'out').read_bytes(),saved)
    def test_deny_legacy_or_different_root_after_enrollment(self):
        p1=self.policy(1,[self.a]);self.get(self.v1,self.a,p1,1)
        with self.assertRaises(IntegrityError):self.get(self.v1,self.a,None,None)
        other=Ed25519PrivateKey.generate()
        other_policy=issue(other,'product',1,[key_id(self.a.public_key())])
        with self.assertRaises(IntegrityError):
            self.get(self.v1,self.a,other_policy,1,root_public=other.public_key())
    def test_wrong_root_wrong_generation_expiry_and_conflicting_policy(self):
        p1=self.policy(1,[self.a]);self.get(self.v1,self.a,p1,1)
        with self.assertRaises(IntegrityError):verify_policy(p1,self.root.public_key(),'product',2)
        with self.assertRaises(IntegrityError):verify_policy(p1,self.b.public_key(),'product',1)
        with self.assertRaises(IntegrityError):verify_policy(p1,self.root.public_key(),'other',1)
        with self.assertRaises(IntegrityError):verify_policy(p1,self.root.public_key(),'product',1,now=int(time.time())+9*86400)
        with self.assertRaises(IntegrityError):self.get(self.v2,self.b,self.policy(1,[self.b]),1)
        with self.assertRaises(IntegrityError):issue(self.root,'product',2,[key_id(self.root.public_key())])
    def test_legacy_cannot_silently_migrate(self):
        self.get(self.v1,self.a,None,None)
        with self.assertRaises(IntegrityError):self.get(self.v2,self.b,self.policy(2,[self.b]),2)
    def test_zero_fast_path_native_equivalence(self):
        import io
        from fusion_release.chunks import iterate,inventory,_split,sha,BLOCK
        source=bytes(12*BLOCK)+b'a'*12345+bytes(9*BLOCK)+b'z'
        ends=_split(source)
        actual=list(iterate(io.BytesIO(source),'cdc'))
        self.assertEqual([off+len(data) for off,data in actual],ends)
        self.assertEqual(inventory(io.BytesIO(source),'cdc'),[[off,len(data),sha(data)] for off,data in actual])
    def test_sparse_publication_whole_restore_and_readiness(self):
        src=self.d/'sparse';size=17*1024**2+17
        with src.open('wb') as f:
            f.write(b'prefix');f.seek(9*1024**2);f.write(b'middle');f.truncate(size)
        info=publish(self.store,src,'product',3,self.b)
        self.write_acl(2,[self.grant('a',self.token_a,[info])])
        out=self.d/'out'
        out.write_bytes(b'old bytes that must not survive')
        result=self.get(info,self.b,self.policy(1,[self.b]),1,whole=True)
        self.assertEqual(result['artifact_bytes'],size)
        self.assertEqual(out.read_bytes(),src.read_bytes())
        self.assertLess((self.store/info['release_id']/'artifact').stat().st_blocks*512,size)
        self.assertLess(out.stat().st_blocks*512,size)
        h=HTTPS(self.origin,self.token_a,self.ca)
        try:
            response=h.request('/healthz');self.assertEqual(response.status,200);response.read()
            self.acl.write_text('broken')
            response=h.request('/healthz');self.assertEqual(response.status,503);response.read()
        finally:h.close()
    def test_policy_revocation_rejected_even_on_existing_output(self):
        p1=self.policy(1,[self.a]);self.get(self.v1,self.a,p1,1)
        with self.assertRaises(IntegrityError):self.get(self.v1,self.a,self.policy(2,[]),2)
        with self.assertRaises(IntegrityError):self.get(self.v1,self.a,p1,1)
