import copy
import json
import os
import random
import sqlite3
import ssl
import http.client
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fusion_release.security_state import SecurityState,read_snapshot,verify_snapshot
from fusion_release.metadata import canonical,key_id,IntegrityError
from fusion_release.access import new_token,token_digest,parse_acl
from fusion_release.client import HTTPS,download
from fusion_release.server import Server
from fusion_release.test_support import tls_fixture,client_tls_fixture
from fusion_release.tls_identity import certificate_pin
from fusion_release.chunks import build
from fusion_release.store import publish
from fusion_release.trust import issue,verify_policy
from fusion_release.receipts import ReceiptLedger,pins,ReceiptLearner

class JournalTests(unittest.TestCase):
    def test_bound_hash_chain_and_concurrent_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'state.sqlite';s=SecurityState(p,capacity=5)
            try:
                s.accept_policy(1,'a'*64)
                with ThreadPoolExecutor(max_workers=6) as pool:list(pool.map(lambda _:s.record('AUTH_DENIED'),range(30)))
                out=s.snapshot();self.assertEqual(out['head']['sequence'],31);self.assertEqual(len(out['events']),5)
                self.assertTrue(verify_snapshot(out,out['head']))
                self.assertEqual(read_snapshot(p),out)
                broken=copy.deepcopy(out);broken['events'][1]['event']['code']='PEER_DENIED'
                with self.assertRaises(ValueError):verify_snapshot(broken)
                with self.assertRaises(ValueError):verify_snapshot(out,{'sequence':0,'digest':'0'*64})
                with self.assertRaises(ValueError):s.accept_policy(1,'b'*64)
                with self.assertRaises(ValueError):s.record('arbitrary payload or token')
            finally:s.close()
            with sqlite3.connect(p) as db:db.execute('UPDATE security_events SET digest=? WHERE seq=31',('b'*64,))
            with self.assertRaises(ValueError):read_snapshot(p)
            with self.assertRaises(ValueError):SecurityState(p,5)
    def test_permissions_and_capacity_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'state.sqlite';s=SecurityState(p,3);s.accept_policy(4,'c'*64);s.close()
            with self.assertRaises(ValueError):SecurityState(p,4)
            s=SecurityState(p,3)
            with self.assertRaises(ValueError):s.accept_policy(3,'c'*64)
            s.close()
            p.chmod(0o644)
            with self.assertRaises(ValueError):SecurityState(p,3)

class HardenedOriginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):build()
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.d=Path(self.temp.name)
        self.publisher=Ed25519PrivateKey.generate();self.root=Ed25519PrivateKey.generate()
        self.ca,self.cert,self.key=tls_fixture(self.d/'tls');self.origin_pin=certificate_pin(Path(self.cert).read_bytes())
        self.client_ca,self.clients=client_tls_fixture(self.d/'clients',['reader-a','reader-b','rotated'])
        _,foreign=client_tls_fixture(self.d/'foreign',['foreign']);self.clients.update(foreign)
        self.pins={n:certificate_pin(Path(pair[0]).read_bytes()) for n,pair in self.clients.items()}
        self.token_a=new_token();self.token_b=new_token();self.src=self.d/'old';self.src.write_bytes(random.Random(109).randbytes(8*1024**2))
        self.new=self.d/'new';data=bytearray(self.src.read_bytes());data[5*1024**2:5*1024**2+4096]=b'x'*4096;self.new.write_bytes(data)
        self.store=self.d/'store';self.info1=publish(self.store,self.src,'secure',1,self.publisher)
        self.info2=publish(self.store,self.new,'secure',2,self.publisher,compress=True,window_base_release=self.info1['release_id'],min_savings_pct=1)
        self.assertEqual(self.info2['segment_status'],'retained')
        self.policy=issue(self.root,'secure',1,[key_id(self.publisher.public_key())])
        self.trust=verify_policy(self.policy,self.root.public_key(),'secure',1)
        self.acl=self.d/'acl.json';self.state=self.d/'security.sqlite';self.server=None
        self.write_acl(1)
        self.start();self.addCleanup(self.stop)
    def grant(self,identity,token,infos,pins):
        return dict(id=identity,token_sha256=token_digest(token),release_ids=[v['release_id'] for v in infos],expires=int(time.time())+600,concurrency=2,requests_per_minute=600,
                    client_spki_sha256=[self.pins[p] for p in pins])
    def write_acl(self,generation,a_pins=('reader-a',),token=None,b_infos=None):
        obj=dict(schema='arf-acl/2',generation=generation,clients=[
            self.grant('a',token or self.token_a,[self.info1,self.info2],a_pins),
            self.grant('b',self.token_b,[self.info2] if b_infos is None else b_infos,['reader-b'])])
        tmp=self.d/'acl.next';tmp.write_bytes(canonical(obj));tmp.chmod(0o600);os.replace(tmp,self.acl);return obj
    def start(self):
        self.server=Server(('127.0.0.1',0),self.store,None,self.cert,self.key,access_file=self.acl,client_ca=self.client_ca,security_state_path=self.state)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.origin=f'https://localhost:{self.server.server_address[1]}'
    def stop(self):
        if self.server is not None:self.server.shutdown();self.server.server_close();self.thread.join(5);self.server=None
    def net(self,who,token):
        c,k=self.clients[who] if who is not None else (None,None)
        return HTTPS(self.origin,token,self.ca,tls_spki_pin=self.origin_pin,client_cert=c,client_key=k)
    def request(self,who,token,info=None,kind='manifest',net=None):
        local=net or self.net(who,token);info=info or self.info2
        try:
            headers={}
            if kind=='pack-segments':headers={'If-Match':'"'+info['segment_sha256']+'"','Range':'bytes=0-0'} if 'segment_sha256' in info else {'Range':'bytes=0-0'}
            r=local.request('/v1/releases/'+info['release_id']+'/'+kind,headers);return r.status,r.read()
        finally:
            if net is None:local.close()
    def get(self,who,token,**kwargs):
        c,k=self.clients[who]
        return download(self.origin,token,self.ca,self.publisher.public_key(),self.info2['release_id'],self.info2['sha256'],'secure',2,self.d/'out',self.d/'state',quota=0,
            trust_policy=self.policy,root_public=self.root.public_key(),policy_generation=1,tls_spki_pin=self.origin_pin,client_cert=c,client_key=k,**kwargs)
    def test_valid_ca_no_enrollment_and_token_theft_fail(self):
        self.assertEqual(self.request('reader-a',self.token_a)[0],200)
        self.assertEqual(self.request('reader-b',self.token_a),(401,b''))
        self.assertEqual(self.request('rotated',self.token_a),(401,b''))
        self.assertEqual(self.request('reader-a',new_token()),(401,b''))
        self.assertEqual(self.request('reader-b',self.token_b,self.info1),(404,b''))
        self.assertEqual(self.request('reader-b',self.token_b,kind='pack-segments'),(404,b''))
        self.assertEqual(self.request('reader-b',self.token_b)[0],200)
        snap=read_snapshot(self.state);codes=[r['event']['code'] for r in snap['events']]
        self.assertIn('PEER_DENIED',codes);self.assertIn('SCOPE_DENIED',codes)
        raw=canonical(snap).decode()
        for secret in [self.token_a,self.token_b,str(self.d),self.pins['reader-a'],self.info1['release_id']]:self.assertNotIn(secret,raw)
    def test_missing_or_untrusted_certificate_handshake_denied(self):
        for who in (None,'foreign'):
            with self.assertRaises((ssl.SSLError,OSError,http.client.HTTPException)):self.request(who,self.token_a)
        for _ in range(50):
            codes=[r['event']['code'] for r in read_snapshot(self.state)['events']]
            if codes.count('TLS_HANDSHAKE_FAILED')>=2:break
            time.sleep(.02)
        self.assertEqual(codes.count('TLS_HANDSHAKE_FAILED'),2)
        self.assertEqual(self.request('reader-a',self.token_a)[0],200)
    def test_rotation_keepalive_and_restart_rollback(self):
        old=self.net('reader-a',self.token_a);self.addCleanup(old.close)
        self.assertEqual(self.request('reader-a',self.token_a,net=old)[0],200)
        obj2=self.write_acl(2,('reader-a','rotated'))
        self.assertEqual(self.request('rotated',self.token_a)[0],200)
        self.assertEqual(self.request('reader-a',self.token_a,net=old)[0],200)
        obj3=self.write_acl(3,('rotated',))
        self.assertEqual(self.request('reader-a',self.token_a,net=old),(401,b''))
        self.assertEqual(self.request('rotated',self.token_a)[0],200)
        old.close();self.stop()
        self.acl.write_bytes(canonical(obj2))
        with self.assertRaises(ValueError):self.start()
        self.acl.write_bytes(canonical(obj3));self.start()
        self.assertEqual(self.request('reader-a',self.token_a),(401,b''))
        self.assertEqual(self.request('rotated',self.token_a)[0],200)
        self.assertEqual(read_snapshot(self.state)['generation'],3)
    def test_downgrade_shared_pins_conflict_and_required_state(self):
        with self.assertRaises(ValueError):Server(('127.0.0.1',0),self.store,None,self.cert,self.key,access_file=self.acl)
        with self.assertRaises(ValueError):Server(('127.0.0.1',0),self.store,None,self.cert,self.key,access_file=self.acl,client_ca=self.client_ca)
        doc=json.loads(self.acl.read_bytes());doc['clients'][1]['client_spki_sha256']=doc['clients'][0]['client_spki_sha256']
        with self.assertRaises(ValueError):parse_acl(canonical(doc),True)
        self.write_acl(1,('rotated',))
        self.assertEqual(self.request('reader-a',self.token_a),(503,b''))
        self.write_acl(2,('reader-a',))
        self.assertEqual(self.request('reader-a',self.token_a)[0],200)
    def test_audit_failure_latches_closed(self):
        from unittest.mock import patch
        with patch.object(self.server.security_state,'record',side_effect=OSError('test failure')):
            self.assertEqual(self.request('reader-b',self.token_a),(503,b''))
            self.assertEqual(self.request('reader-a',self.token_a),(503,b''))
        self.assertTrue(self.server.audit_failed);self.assertEqual(self.server.audit_failures,1)
    def test_exact_mtls_with_receipt_and_distinct_signers(self):
        self.d.joinpath('out').write_bytes(self.src.read_bytes())
        receiver=Ed25519PrivateKey.generate();verifier=Ed25519PrivateKey.generate()
        with ReceiptLedger(self.d/'ledger.sqlite',verifier.public_key()) as ledger:
            c=ledger.issue(pins(self.origin,self.trust,self.publisher.public_key(),receiver.public_key(),'a'*64,self.info2['release_id'],self.info2['sha256'],
                                'secure',2,self.info2['size'],self.origin_pin,'window-reference'),verifier)
            r=self.get('reader-a',self.token_a,strategy='window-reference',receipt_challenge=c,receipt_key=receiver,receipt_verifier_public=verifier.public_key())
            self.assertEqual(r['receipt_status'],'signed');self.assertEqual(r['layout'],'window-reference')
            self.assertEqual(self.d.joinpath('out').read_bytes(),self.new.read_bytes())
            self.assertTrue(ReceiptLearner(ledger).ingest(canonical(r['receipt']),receiver.public_key()))
    def test_bad_client_key_pin_precondition(self):
        cert,key=self.clients['reader-a']
        with self.assertRaises(ValueError):HTTPS(self.origin,self.token_a,self.ca,client_cert=cert,client_key=key)
        Path(key).chmod(0o644)
        with self.assertRaises(ValueError):self.net('reader-a',self.token_a)
