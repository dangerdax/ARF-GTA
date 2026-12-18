import copy
import json
import random
import tempfile
import time
import threading
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fusion_release.receipts import (ReceiptLedger,ReceiptLearner,pins,prepare,complete,verify_receipt,DOMAIN)
from fusion_release.metadata import canonical,key_id,IntegrityError
from fusion_release.trust import issue,verify_policy
from fusion_release.digital_twin import STAGES
from fusion_release.client import download
from fusion_release.store import publish
from fusion_release.server import Server,Handler
from fusion_release.test_support import tls_fixture
from fusion_release.chunks import build
from fusion_release.tls_identity import certificate_pin

class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)
        self.root=Ed25519PrivateKey.generate();self.pub=Ed25519PrivateKey.generate();self.rec=Ed25519PrivateKey.generate();self.verifier=Ed25519PrivateKey.generate()
        self.policy=issue(self.root,'app',1,[key_id(self.pub.public_key())]);self.trust=verify_policy(self.policy,self.root.public_key(),'app',1)
        self.expected=pins('https://localhost:8443',self.trust,self.pub.public_key(),self.rec.public_key(),'a'*64,'b'*64,'c'*64,'app',1,1024,'d'*64)
        self.ledger_path=self.path/'receipts.sqlite';self.ledger=ReceiptLedger(self.ledger_path,self.verifier.public_key());self.addCleanup(self.ledger.close)
    def row(self):
        times=dict.fromkeys(STAGES,1000)
        return {'layout':'whole','artifact_bytes':1024,'http_body_bytes':1500,'requests':2,'reused_bytes':0,'downloaded_bytes':1024,
            'decision':{'route_features':{'schema':'arf-route-features/1','params':[80,40,350*1024**2,600*1024**2],
                'artifact_bytes':1024,'authorized':'whole','candidates':[dict(name='whole',wire=1024,requests=1,raw_network=1024,compressed=0,base_scan=0)]},
                'route_timing':dict(schema='arf-route-timing/1',observed='whole',stages_ns=times,total_ns=sum(times.values()),learning_eligible=True)}}
    def signed(self):
        c=self.ledger.issue(self.expected,self.verifier)
        return canonical(complete(c,self.rec,self.row(),'auto',0))
    def test_signature_tamper_key_binding_and_canonical(self):
        raw=self.signed();self.assertEqual(verify_receipt(raw,self.rec.public_key(),self.verifier.public_key())['observed'],'whole')
        with self.assertRaises(IntegrityError):self.ledger.accept(raw,self.pub.public_key())
        corrupted=json.loads(raw);corrupted['signed']['http_body_bytes']+=1
        with self.assertRaises(IntegrityError):self.ledger.accept(canonical(corrupted),self.rec.public_key())
        with self.assertRaises(IntegrityError):self.ledger.accept(raw+b' ',self.rec.public_key())
        with self.assertRaises(IntegrityError):self.ledger.accept(b'{"signed":{},"signed":{},"signature":"x"}',self.rec.public_key())
        self.assertEqual(self.ledger.accept(raw,self.rec.public_key())['status'],'installed')
    def test_replay_survives_reopen_concurrency_and_cross_ledger(self):
        raw=self.signed()
        def claim():
            with ReceiptLedger(self.ledger_path,self.verifier.public_key()) as l:
                try:l.accept(raw,self.rec.public_key());return True
                except IntegrityError:return False
        with ThreadPoolExecutor(max_workers=6) as pool:results=list(pool.map(lambda _:claim(),range(6)))
        self.assertEqual(sum(results),1)
        self.assertFalse(claim())
        with ReceiptLedger(self.path/'other.sqlite',self.verifier.public_key()) as l:
            with self.assertRaises(IntegrityError):l.accept(raw,self.rec.public_key())
    def test_expiry_capacity_and_clock_rollback(self):
        now=int(time.time())
        with ReceiptLedger(self.path/'limited.sqlite',self.verifier.public_key(),capacity=1) as l:
            c=l.issue(self.expected,self.verifier,ttl=2,now=now);raw=canonical(complete(c,self.rec,self.row(),'auto',0))
            with self.assertRaises(IntegrityError):l.issue(self.expected,self.verifier,now=now)
            l.issue(self.expected,self.verifier,now=now+2)
            with self.assertRaises(IntegrityError):l.accept(raw,self.rec.public_key(),now=now+2)
            with self.assertRaises(IntegrityError):l.issue(self.expected,self.verifier,now=now+1)
    def test_pin_wrong_origin_policy_key_and_strategy(self):
        c=self.ledger.issue(self.expected,self.verifier)
        for origin,private,verified,requested in [('https://localhost:8444',self.rec,self.trust,'auto'),
                ('https://localhost:8443',self.pub,self.trust,'auto'),('https://localhost:8443',self.rec,None,'auto'),
                ('https://localhost:8443',self.rec,self.trust,'whole')]:
            with self.assertRaises(IntegrityError):prepare(c,private,self.verifier.public_key(),origin,verified,self.pub.public_key(),'b'*64,'c'*64,'app',1,requested)
        out=prepare(c,self.rec,self.verifier.public_key(),'https://localhost:8443',self.trust,self.pub.public_key(),'b'*64,'c'*64,'app',1,'auto')
        self.assertEqual(c,out);self.assertIsNot(c,out)
    def test_signed_malformed_and_unissued_are_not_accepted(self):
        raw=self.signed()
        for change in ('nonce','stage','route','policy','counter','rate','strategy'):
            obj=json.loads(raw);b=obj['signed']
            if change=='nonce':b['challenge']['nonce']='e'*64
            if change=='stage':b['timing']['total_ns']+=1
            if change=='route':b['features']['authorized']='fixed'
            if change=='policy':b['challenge']['policy_generation']=2
            if change=='counter':b['reused_bytes']=1024
            if change=='rate':b['features']['params'][0]=True
            if change=='strategy':b['requested']='whole'
            obj['signature']=self.rec.sign(DOMAIN+canonical(b)).hex()
            with self.subTest(change=change),self.assertRaises(IntegrityError):self.ledger.accept(canonical(obj),self.rec.public_key())
        self.ledger.accept(raw,self.rec.public_key())
    def test_verifier_pin_and_ledger_permissions(self):
        c=self.ledger.issue(self.expected,self.verifier)
        with self.assertRaises(IntegrityError):prepare(c,self.rec,self.pub.public_key(),'https://localhost:8443',self.trust,self.pub.public_key(),'b'*64,'c'*64,'app',1,'auto')
        with self.assertRaises(IntegrityError):ReceiptLedger(self.ledger_path,self.pub.public_key())
        bad=self.path/'public.sqlite';bad.touch(mode=0o644);bad.chmod(0o644)
        with self.assertRaises(IntegrityError):ReceiptLedger(bad,self.verifier.public_key())
        with self.assertRaises(IntegrityError):self.ledger.issue(self.expected,self.rec)
    def test_receipt_learner_replay_and_scope_isolation(self):
        learner=ReceiptLearner(self.ledger);raw=self.signed()
        self.assertTrue(learner.ingest(raw,self.rec.public_key()));self.assertEqual(learner.twin.entries,2);tick=learner.twin.tick
        with self.assertRaises(IntegrityError):learner.ingest(raw,self.rec.public_key())
        self.assertEqual(learner.twin.tick,tick)
        # A different audience has independent state.
        c=self.ledger.issue(dict(self.expected,audience='f'*64),self.verifier)
        raw=canonical(complete(c,self.rec,self.row(),'auto',0));self.assertTrue(learner.ingest(raw,self.rec.public_key()))
        self.assertEqual(learner.twin.entries,4)
        c=self.ledger.issue(self.expected,self.verifier)
        row=self.row();row['decision']['route_timing']['learning_eligible']=False
        raw=canonical(complete(c,self.rec,row,'auto',1))
        self.assertFalse(learner.ingest(raw,self.rec.public_key()));self.assertEqual(learner.twin.tick,tick+1)

class ReceiptTransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):build()
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.d=Path(self.temp.name)
        self.root=Ed25519PrivateKey.generate();self.publisher=Ed25519PrivateKey.generate();self.receiver=Ed25519PrivateKey.generate();self.verifier=Ed25519PrivateKey.generate()
        self.src=self.d/'source';self.src.write_bytes(random.Random(81).randbytes(2*1024**2)+b'A'*(2*1024**2))
        self.info=publish(self.d/'store',self.src,'receipts',1,self.publisher,compress=True)
        self.policy=issue(self.root,'receipts',1,[key_id(self.publisher.public_key())])
        self.trust=verify_policy(self.policy,self.root.public_key(),'receipts',1)
        self.ca,cert,key=tls_fixture(self.d/'tls');self.tls_pin=certificate_pin(Path(cert).read_bytes());self.token='receipt-test-token-more-than-thirty-two-characters'
        self.server=Server(('127.0.0.1',0),self.d/'store',self.token,cert,key)
        class CountingHandler(Handler):
            def do_GET(handler):
                handler.server.receipt_test_requests+=1
                return super().do_GET()
        self.server.receipt_test_requests=0;self.server.RequestHandlerClass=CountingHandler
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.origin=f'https://localhost:{self.server.server_address[1]}';self.addCleanup(self.close_server)
        self.ledger=ReceiptLedger(self.d/'ledger.sqlite',self.verifier.public_key());self.addCleanup(self.ledger.close)
    def close_server(self):self.server.shutdown();self.server.server_close();self.thread.join(5)
    def challenge(self,strategy='auto',size=None,tls_pin=None):
        info=self.info
        return self.ledger.issue(pins(self.origin,self.trust,self.publisher.public_key(),self.receiver.public_key(),'a'*64,info['release_id'],info['sha256'],'receipts',1,info['size'] if size is None else size,self.tls_pin if tls_pin is None else tls_pin,strategy),self.verifier)
    def get(self,c,tag='one',strategy='auto',**kw):
        return download(self.origin,self.token,self.ca,self.publisher.public_key(),self.info['release_id'],self.info['sha256'],'receipts',1,self.d/('out-'+tag),self.d/('state-'+tag),quota=0,trust_policy=self.policy,root_public=self.root.public_key(),policy_generation=1,strategy=strategy,receipt_challenge=c,receipt_key=self.receiver,receipt_verifier_public=self.verifier.public_key(),**kw)
    def test_real_success_existing_no_unauthorized_learning(self):
        c=self.challenge();r=self.get(c)
        self.assertEqual(r['receipt_status'],'signed');self.assertEqual((self.d/'out-one').read_bytes(),self.src.read_bytes())
        learner=ReceiptLearner(self.ledger);self.assertTrue(learner.ingest(canonical(r['receipt']),self.receiver.public_key()))
        requests=self.server.receipt_test_requests
        with self.assertRaises(IntegrityError):self.get(c)
        self.assertEqual(self.server.receipt_test_requests,requests)
        c=self.challenge();r2=self.get(c);self.assertEqual(r2['receipt']['signed']['status'],'existing-verified')
        self.assertFalse(learner.ingest(canonical(r2['receipt']),self.receiver.public_key()))
        self.assertEqual(learner.twin.tick,1)
        for secret in [str(self.d),self.token,self.origin]:
            self.assertNotIn(secret,canonical(r['receipt']).decode())
    def test_wrong_size_and_corruption_no_install(self):
        c=self.challenge(size=self.info['size']+1)
        with self.assertRaises(IntegrityError):self.get(c)
        self.assertFalse((self.d/'out-one').exists())
        pack=self.d/'store'/self.info['release_id']/'pack-whole'
        with pack.open('r+b') as f:f.seek(10);x=f.read(1);f.seek(10);f.write(bytes([x[0]^128]))
        c=self.challenge('whole-zstd')
        with self.assertRaises(IntegrityError):self.get(c,strategy='whole-zstd')
        self.assertFalse((self.d/'out-one').exists())
    def test_interruption_no_success_receipt(self):
        c=self.challenge('fixed-zstd')
        with self.assertRaises(InterruptedError):self.get(c,strategy='fixed-zstd',stop_after_batches=1)
        self.assertFalse((self.d/'out-one').exists())

    def test_forged_handshake_before_http_and_peer_substitution(self):
        # Normal CA/hostname validation succeeds with the fixture's actual
        # certificate, but an authenticated challenge pinning another key fails.
        c=self.challenge(tls_pin='f'*64)
        with self.assertRaises(IntegrityError):self.get(c)
        self.assertEqual(self.server.receipt_test_requests,0)
        self.assertFalse((self.d/'out-one').exists())
        # Tamper with the issuer signature, even though all pins are correct.
        c=self.challenge();c['challenge_signature']='0'*128
        with self.assertRaises(IntegrityError):self.get(c,tag='forged')
        self.assertEqual(self.server.receipt_test_requests,0)
        self.assertFalse((self.d/'out-forged').exists())
        c=self.challenge()
        with self.assertRaises(IntegrityError):self.get(c,tag='conflict',tls_spki_pin='e'*64)
        self.assertEqual(self.server.receipt_test_requests,0)
        # Correct distinct key, valid challenge and exact install.
        c=self.challenge();self.assertEqual(self.get(c,tag='valid')['receipt_status'],'signed')

    def test_receipt_sign_failure_reports_installed_without_receipt(self):
        from unittest.mock import patch
        c=self.challenge()
        with patch('fusion_release.receipts.complete',side_effect=IntegrityError('test signing failure')):
            r=self.get(c)
        self.assertEqual(r['receipt_status'],'unavailable-after-verification')
        self.assertNotIn('receipt',r)
        self.assertEqual((self.d/'out-one').read_bytes(),self.src.read_bytes())
