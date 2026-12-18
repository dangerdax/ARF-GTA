import hashlib
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fusion_release.chunks import build
from fusion_release.security_state import SecurityState, read_export
from fusion_release.state_recovery import verified_state_copy, MAX_RECOVERY_BYTES
from fusion_release.witness import check_lineage
from test_witness_origin import WitnessFixture

class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):build()
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.f=WitnessFixture(temp.name,capacity=16);self.addCleanup(self.f.stop)
        self.backup=self.f.d/'backup.sqlite';self.target=self.f.d/'restored.sqlite'
    def copy(self,source=None,target=None,**kwargs):
        f=self.f
        return verified_state_copy(source or f.state,target or self.backup,f.acl,
            f.approval,f.witness_pub,'witness-lab',**dict({'offline':True},**kwargs))
    def test_roundtrip_exact_private_no_promotion(self):
        f=self.f;s=SecurityState(f.state,16,witness=f.body());s.record('AUTH_DENIED');s.close()
        original=f.state.read_bytes();before=read_export(f.state)
        first=self.copy();second=self.copy(self.backup,self.target,restore=True)
        self.assertEqual(f.state.read_bytes(),original)
        for path,result in [(self.backup,first),(self.target,second)]:
            self.assertEqual(read_export(path),before)
            self.assertEqual(path.stat().st_mode&0o777,0o600)
            self.assertEqual(path.stat().st_nlink,1)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),result['file_sha256'])
            self.assertFalse(result['promoted'])
            self.assertEqual(result['remaining_witness_budget'],check_lineage(before,f.body()))
    def test_stale_backup_rejected_after_external_checkpoint(self):
        f=self.f;self.copy()
        s=SecurityState(f.state,16,witness=f.body());s.record('AUTH_DENIED');s.close()
        f.approve()
        with self.assertRaises(ValueError):self.copy(self.backup,self.target,restore=True)
        self.assertFalse(self.target.exists())
    def test_approved_successor_not_already_installed(self):
        f=self.f;f.write_acl(2,'new');f.approve()
        with self.assertRaisesRegex(ValueError,'already installed'):self.copy()
        self.assertFalse(self.backup.exists())
        f.start();self.assertEqual(f.request('new'),(200,f.src.read_bytes()));f.stop()
        self.copy();self.assertEqual(read_export(self.backup)['policy']['generation'],2)
    def test_wrong_acl_and_signature_fail(self):
        f=self.f;original=f.approval.read_bytes();f.write_acl(2,'new')
        with self.assertRaises(ValueError):self.copy()
        f.write_acl(1,'old');f.approval.write_bytes(original+b' ')
        with self.assertRaises(ValueError):self.copy()
        self.assertFalse(self.backup.exists())
    def test_missing_source_and_unsafe_files(self):
        f=self.f
        with self.assertRaises(FileNotFoundError):self.copy(f.d/'absent')
        alias=f.d/'alias';alias.symlink_to(f.state)
        with self.assertRaises(ValueError):self.copy(alias)
        f.state.chmod(0o644)
        with self.assertRaises(ValueError):self.copy()
        f.state.chmod(0o600);f.d.chmod(0o755)
        try:
            with self.assertRaises(ValueError):self.copy()
        finally:f.d.chmod(0o700)
        self.assertFalse(self.backup.exists())
    def test_existing_target_sidecar_and_confirmation(self):
        with self.assertRaises(ValueError):self.copy(offline=False)
        self.backup.write_bytes(b'preserve')
        with self.assertRaises(FileExistsError):self.copy()
        self.assertEqual(self.backup.read_bytes(),b'preserve');self.backup.unlink()
        sidecar=Path(str(self.backup)+'-wal');sidecar.write_bytes(b'preserve')
        with self.assertRaises(ValueError):self.copy()
        self.assertEqual(sidecar.read_bytes(),b'preserve')
        self.assertFalse(self.backup.exists())
    def test_corrupt_record_fails(self):
        f=self.f
        with sqlite3.connect(f.state) as db:db.execute("UPDATE security_events SET digest=?",('0'*64,))
        with self.assertRaises(ValueError):self.copy()
        self.assertFalse(self.backup.exists())
    def test_live_schema_mutation_fails_closed(self):
        f=self.f;f.start();self.assertEqual(f.request(),(200,f.src.read_bytes()))
        with sqlite3.connect(f.state) as db:
            db.execute('CREATE TRIGGER injected AFTER INSERT ON security_events BEGIN SELECT 1; END')
        self.assertEqual(f.request(),(503,b''));f.stop()
        with self.assertRaises(ValueError):self.copy()
        with self.assertRaises(ValueError):SecurityState(f.state,16,witness=f.body())
        self.assertFalse(self.backup.exists())
    def test_publication_failure_cleans_staging(self):
        original=self.f.state.read_bytes()
        with patch('fusion_release.state_recovery.os.link',side_effect=OSError('fixture')):
            with self.assertRaises(OSError):self.copy()
        self.assertFalse(self.backup.exists())
        self.assertEqual(list(self.f.d.glob('.arf-recovery-*')),[])
        self.assertEqual(self.f.state.read_bytes(),original)
    def test_oversize_rejected_before_open(self):
        large=self.f.d/'large.sqlite';large.touch(mode=0o600)
        with large.open('r+b') as stream:stream.truncate(MAX_RECOVERY_BYTES+1)
        with self.assertRaisesRegex(ValueError,'size bound'):self.copy(large)
        self.assertFalse(self.backup.exists())
    def test_committed_crash_wal_reconstructed(self):
        f=self.f
        code="from fusion_release.security_state import SecurityState;import os,sys;s=SecurityState(sys.argv[1],16);s.record('AUTH_DENIED');os._exit(37)"
        self.assertEqual(subprocess.run([sys.executable,'-c',code,str(f.state)]).returncode,37)
        self.assertTrue(Path(str(f.state)+'-wal').exists())
        self.assertEqual(self.copy()['retained_events'],2)
        self.assertEqual(read_export(self.backup),read_export(f.state))
        self.copy(self.backup,self.target,restore=True)
        self.assertEqual(read_export(self.backup),read_export(self.target))
    def test_live_restored_origin_and_missing_state(self):
        f=self.f;f.start();self.assertEqual(f.request(),(200,f.src.read_bytes()))
        self.assertEqual(f.request(token='0'*64),(401,b''));f.stop();f.approve();self.copy()
        original=f.d/'quarantine';f.state.rename(original)
        for suffix in ('-wal','-shm','-journal'):
            sidecar=Path(str(f.state)+suffix)
            if sidecar.exists():sidecar.rename(Path(str(original)+suffix))
        with self.assertRaises(FileNotFoundError):f.start()
        self.copy(self.backup,f.state,restore=True)
        self.assertEqual(read_export(original),read_export(f.state))
        f.start();self.assertEqual(f.request(),(200,f.src.read_bytes()))
        self.assertEqual(f.request(token='0'*64),(401,b''));f.stop()
        self.assertGreaterEqual(check_lineage(read_export(f.state),f.body()),0)
