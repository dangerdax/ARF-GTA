import copy
import json
import os
import random
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from fusion_release.security_state import SecurityState,read_export
from fusion_release.witness import issue_approval,verify_approval,check_lineage,policy_file
from fusion_release.metadata import canonical,digest
from fusion_release.access import new_token,token_digest
from fusion_release.client import HTTPS
from fusion_release.server import Server
from fusion_release.test_support import tls_fixture,client_tls_fixture
from fusion_release.tls_identity import certificate_pin
from fusion_release.store import publish
from fusion_release.chunks import build

class WitnessStateTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.d=Path(temp.name)
        self.key=Ed25519PrivateKey.generate();self.public=self.key.public_key();self.path=self.d/'state.sqlite'
        self.p1={'generation':1,'fingerprint':'1'*64};self.p2={'generation':2,'fingerprint':'2'*64}
        s=SecurityState(self.path,4);s.accept_policy(1,'1'*64);s.close()
        self.e=read_export(self.path);self.approval=issue_approval(self.e,self.p1,self.key,'lab')
        self.body=verify_approval(self.approval,self.public,'lab')
    def test_signature_scope_key_and_canonical_binding(self):
        for raw,key,origin in [(self.approval,Ed25519PrivateKey.generate().public_key(),'lab'),
                              (self.approval,self.public,'other'),(self.approval+b'\n',self.public,'lab')]:
            with self.assertRaises(ValueError):verify_approval(raw,key,origin)
        e=json.loads(self.approval);e['signed']['approved_policy']=self.p2
        with self.assertRaises(ValueError):verify_approval(canonical(e),self.public,'lab')
        invalid=copy.deepcopy(self.e);invalid['policy']['generation']=2
        with self.assertRaises(ValueError):issue_approval(invalid,self.p2,self.key,'lab')
    def test_seeded_single_byte_approval_mutations_rejected(self):
        rng=random.Random(177001)
        for _ in range(1000):
            raw=bytearray(self.approval);i=rng.randrange(len(raw));raw[i]^=1<<rng.randrange(8)
            with self.assertRaises(ValueError):verify_approval(bytes(raw),self.public,'lab')
    def test_missing_state_is_not_recreated(self):
        self.path.unlink()
        with self.assertRaises(FileNotFoundError):SecurityState(self.path,4,witness=self.body)
        self.assertFalse(self.path.exists())
    def test_exact_approval_and_budget(self):
        s=SecurityState(self.path,4,witness=self.body)
        try:
            for gen,fp in [(1,'0'*64),(2,'2'*64)]:
                with self.assertRaises(ValueError):s.accept_policy(gen,fp)
            for _ in range(4):self.assertTrue(s.record('AUTH_DENIED'))
            self.assertFalse(s.record('AUTH_DENIED'))
        finally:s.close()
        self.assertEqual(check_lineage(read_export(self.path),self.body),0)
        s=SecurityState(self.path,4,witness=self.body);s.close()
    def test_independent_floor_rejects_restored_and_forked_state(self):
        backup=self.d/'backup';shutil.copyfile(self.path,backup);backup.chmod(0o600)
        s=SecurityState(self.path,4);s.record('AUTH_DENIED');s.close()
        newer=issue_approval(read_export(self.path),self.p2,self.key,'lab',self.approval)
        b=verify_approval(newer,self.public,'lab')
        with self.assertRaises(ValueError):SecurityState(backup,4,witness=b)
        s=SecurityState(backup,4);s.record('PEER_DENIED');s.close()
        with self.assertRaises(ValueError):SecurityState(backup,4,witness=b)
        s=SecurityState(self.path,4,witness=b);s.accept_policy(2,'2'*64);s.close()
        self.assertEqual(read_export(self.path)['policy'],self.p2)
        self.assertEqual(check_lineage(read_export(self.path),b),3)
    def test_witness_rejects_uninstalled_predecessor_and_policy_conflict(self):
        newer=issue_approval(self.e,self.p2,self.key,'lab',self.approval)
        with self.assertRaises(ValueError):issue_approval(self.e,self.p2,self.key,'lab',newer)
        with self.assertRaises(ValueError):issue_approval(self.e,{'generation':1,'fingerprint':'9'*64},self.key,'lab',self.approval)
    def test_lost_lineage_after_unwitnessed_pruning_denied(self):
        s=SecurityState(self.path,4)
        for _ in range(5):s.record('AUTH_DENIED')
        s.close()
        with self.assertRaises(ValueError):SecurityState(self.path,4,witness=self.body)
    def test_changed_checkpoint_fingerprint_even_with_same_head_denied(self):
        e=copy.deepcopy(self.e);e['policy']['fingerprint']='a'*64
        with self.assertRaises(ValueError):check_lineage(e,self.body)

class WitnessFixture:
    def __init__(self, d, source=None, capacity=64):
        self.d=Path(d);self.capacity=capacity;self.server=None
        self.ca,self.cert,self.key=tls_fixture(self.d/'tls')
        self.pin=certificate_pin(Path(self.cert).read_bytes())
        self.client_ca,self.clients=client_tls_fixture(self.d/'clients',['old','new'])
        self.pins={k:certificate_pin(Path(v[0]).read_bytes()) for k,v in self.clients.items()}
        self.pub=Ed25519PrivateKey.generate();self.witness=Ed25519PrivateKey.generate()
        self.witness_pub=self.d/'witness.pub';self.witness_pub.write_bytes(self.witness.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        self.approval=self.d/'approval';self.acl=self.d/'acl';self.state=self.d/'state.sqlite'
        self.src=self.d/'src'
        self.src.write_bytes(random.Random(48129).randbytes(256*1024) if source is None else Path(source).read_bytes())
        self.store=self.d/'store';self.rel=publish(self.store,self.src,'witness',1,self.pub)
        self.token=new_token();self.expires=int(time.time())+3600
        self.write_acl(1,'old')
        s=SecurityState(self.state,self.capacity);p=policy_file(self.acl);s.accept_policy(p['generation'],p['fingerprint']);s.close()
        self.approve(first=True)
    def write_acl(self,generation,who):
        obj=dict(schema='arf-acl/2',generation=generation,clients=[dict(id='reader',token_sha256=token_digest(self.token),release_ids=[self.rel['release_id']],expires=self.expires,concurrency=8,requests_per_minute=60000,client_spki_sha256=[self.pins[who]])])
        tmp=self.d/'acl.next';tmp.write_bytes(canonical(obj));tmp.chmod(0o600);os.replace(tmp,self.acl)
    def approve(self,first=False):
        raw=issue_approval(read_export(self.state),policy_file(self.acl),self.witness,'witness-lab',None if first else self.approval.read_bytes())
        self.approval.write_bytes(raw);return raw
    def body(self):
        return verify_approval(self.approval.read_bytes(),self.witness.public_key(),'witness-lab')
    def start(self,witnessed=True):
        kwargs=dict(witness_approval=self.approval,witness_public_key=self.witness_pub,witness_origin_id='witness-lab') if witnessed else {}
        self.server=Server(('127.0.0.1',0),self.store,None,self.cert,self.key,max_connections=32,access_file=self.acl,client_ca=self.client_ca,security_state_path=self.state,audit_capacity=self.capacity,**kwargs)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.origin=f'https://localhost:{self.server.server_address[1]}'
    def stop(self):
        if self.server:
            self.server.shutdown();self.server.server_close();self.thread.join(5);self.server=None
    def request(self,who='old',token=None,kind='artifact'):
        c,k=self.clients[who]
        n=HTTPS(self.origin,self.token if token is None else token,self.ca,tls_spki_pin=self.pin,client_cert=c,client_key=k)
        try:
            r=n.request('/v1/releases/'+self.rel['release_id']+'/'+kind,{});return r.status,r.read()
        finally:n.close()

class WitnessOriginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):build()
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.f=WitnessFixture(temp.name,capacity=16);self.addCleanup(self.f.stop)
    def test_live_unsigned_upgrade_and_conflict_denied(self):
        f=self.f;f.start()
        self.assertEqual(f.request(),(200,f.src.read_bytes()))
        f.write_acl(2,'old');self.assertEqual(f.request(),(503,b''))
        f.write_acl(1,'new');self.assertEqual(f.request('new'),(503,b''))
        f.write_acl(1,'old');self.assertEqual(f.request(),(200,f.src.read_bytes()))
    def test_signed_rotation_restored_db_missing_db_and_recovery(self):
        f=self.f;f.start();f.request(token=new_token());f.stop()
        backup=f.d/'old.sqlite';shutil.copyfile(f.state,backup);backup.chmod(0o600)
        # Advance the journal before the independently witnessed rotation.
        s=SecurityState(f.state,16,witness=f.body());s.record('PEER_DENIED');s.close()
        f.write_acl(2,'new');f.approve();f.start()
        self.assertEqual(f.request('old'),(401,b''));self.assertEqual(f.request('new'),(200,f.src.read_bytes()));f.stop()
        good=f.d/'good.sqlite';os.replace(f.state,good)
        shutil.copyfile(backup,f.state);f.state.chmod(0o600)
        with self.assertRaises(ValueError):f.start()
        f.state.unlink()
        with self.assertRaises(FileNotFoundError):f.start()
        self.assertFalse(f.state.exists())
        os.replace(good,f.state);f.start()
        self.assertEqual(f.request('new'),(200,f.src.read_bytes()))
    def test_denial_sampling_does_not_erase_floor(self):
        f=self.f;f.start();wrong=new_token()
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(lambda _:f.request(token=wrong),range(32)))
        self.assertEqual(results,[(401,b'')]*32)
        stats=f.server.audit_stats();self.assertEqual(stats['observed'],32);self.assertGreater(stats['suppressed'],0);self.assertEqual(stats['persisted']+stats['suppressed'],32)
        self.assertEqual(f.request(),(200,f.src.read_bytes()))
        self.assertGreaterEqual(check_lineage(read_export(f.state),f.body()),0)
    def test_audit_storage_failure_fails_closed_in_witness_mode(self):
        f=self.f;f.start()
        with patch.object(f.server.security_state,'record',side_effect=OSError('fixture')):
            self.assertEqual(f.request(token=new_token()),(503,b''))
            self.assertEqual(f.request(),(503,b''))
        self.assertEqual(f.server.audit_stats()['storage_failures'],1)
    def test_corrupt_oversized_journal_denies_live_transfer_and_recovers(self):
        f=self.f;f.start()
        self.assertEqual(f.request(),(200,f.src.read_bytes()))
        before=read_export(f.state)
        with sqlite3.connect(f.state) as db:
            db.execute('UPDATE security_events SET event=zeroblob(2097152)')
        self.assertEqual(f.request(),(503,b''))
        self.assertEqual(f.request(),(503,b''))
        f.stop()
        # Repair only the previously captured canonical record, then require
        # full independent witness validation again on controlled restart.
        with sqlite3.connect(f.state) as db:
            for row in before['journal']['events']:
                event=row['event']
                db.execute('UPDATE security_events SET event=? WHERE seq=?',
                           (canonical(event),event['sequence']))
        self.assertEqual(read_export(f.state),before)
        f.start()
        self.assertEqual(f.request(),(200,f.src.read_bytes()))
    def test_incomplete_witness_config_rejected(self):
        f=self.f
        with self.assertRaises(ValueError):
            Server(('127.0.0.1',0),f.store,None,f.cert,f.key,access_file=f.acl,client_ca=f.client_ca,security_state_path=f.state,witness_approval=f.approval)
