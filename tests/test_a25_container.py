"""Local tests of the exact context gate and fixed container entrypoint."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'packaging'))
from container_gate import image_lock,stage
from container_pilot_smoke import server_tls
from cryptography import x509

class ContainerGateTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.d=Path(temp.name)
        self.root=self.d/'root';(self.root/'packaging').mkdir(parents=True)
        for name in ('Dockerfile.pilot','container-input-lock.json','pilot-container.sh'):
            shutil.copyfile(ROOT/'packaging'/name,self.root/'packaging'/name)
        self.wheelhouse=self.d/'wheels';self.wheelhouse.mkdir()
        self.release=self.d/'release';self.release.mkdir()
        self.output=self.d/'context'
        (self.root/'requirements-release.lock').write_text('runtime lock')
        (self.release/'release-wheel.lock').write_text('release lock')
        def entry(base,name,group):
            path=base/(name+'.whl');path.write_bytes(name.encode())
            return dict(filename=path.name,group=group,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        self.report=dict(toolchain=dict(python='3.12.16'),source_ref='fixture',
            dependencies=dict(selected=[entry(self.wheelhouse,'runtime','runtime'),entry(self.wheelhouse,'build','build')]),
            wheel=entry(self.release,'candidate','release'))
        (self.root/'never-copy.key').write_bytes(b'private fixture marker')
    def staged(self):
        with patch('container_gate.verify',return_value=self.report):
            return stage(self.root,self.wheelhouse,self.release,self.output)
    def test_pinned_base_lock_matches_both_stages(self):
        lock=image_lock(self.root)
        self.assertEqual(lock['platform'],'linux/amd64')
        p=self.root/'packaging/Dockerfile.pilot';p.write_text(p.read_text().replace(lock['base']['manifest_digest'],'sha256:'+'0'*64,1))
        with self.assertRaises(ValueError):image_lock(self.root)
    def test_exact_context_excludes_build_and_private_files(self):
        result=self.staged()
        self.assertEqual(set(result['files']),{'Dockerfile','pilot-container.sh','requirements-release.lock','release-wheel.lock','wheels/runtime.whl','wheels/candidate.whl'})
        self.assertFalse((self.output/'wheels/build.whl').exists())
        self.assertFalse((self.output/'never-copy.key').exists())
        for p,h in result['files'].items():
            self.assertEqual(hashlib.sha256((self.output/p).read_bytes()).hexdigest(),h)
    def test_no_overwrite_existing_context(self):
        self.output.mkdir();p=self.output/'keep';p.write_text('keep')
        with self.assertRaises(ValueError):self.staged()
        self.assertEqual(p.read_text(),'keep')
    def test_tampered_wheel_denied_and_context_removed(self):
        (self.release/'candidate.whl').write_bytes(b'changed')
        with self.assertRaises(ValueError):self.staged()
        self.assertFalse(self.output.exists())
    def test_wrong_python_version_denied(self):
        self.report['toolchain']['python']='3.13.1'
        with self.assertRaises(ValueError):self.staged()
        self.assertFalse(self.output.exists())
    def test_scanner_lock_drift_denied(self):
        p=self.root/'packaging/container-input-lock.json'
        lock=json.loads(p.read_text());lock['scanner']['asset']='unexpected.tar.gz'
        p.write_text(json.dumps(lock))
        with self.assertRaises(ValueError):image_lock(self.root)
    def test_network_server_certificate_has_both_dns_names(self):
        ca,cert,key=server_tls(self.d)
        leaf=x509.load_pem_x509_certificate(cert.read_bytes())
        names=leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName)
        self.assertEqual(set(names),{'arf-origin','localhost'})
        self.assertEqual(key.stat().st_mode&0o777,0o600)
        leaf.verify_directly_issued_by(x509.load_pem_x509_certificate(ca.read_bytes()))

class EntrypointTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.d=Path(temp.name)
        self.fake=self.d/'arf-fusion';self.fake.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n');self.fake.chmod(0o700)
        self.entry=self.d/'pilot-container.sh'
        self.entry.write_text((ROOT/'packaging/pilot-container.sh').read_text().replace('/opt/arf/bin/arf-fusion',str(self.fake)))
        self.env={'ARF_CONTROLLED_NETWORK':'1','ARF_SERVER_SPKI_SHA256':'1'*64,
                  'ARF_MONITOR_SPKI_SHA256':'2'*64,'ARF_ORIGIN_ID':'pilot-fixture'}
    def run_entry(self,*args,env=None):
        return subprocess.run(['/bin/sh',str(self.entry),*args],env=self.env if env is None else env,capture_output=True,text=True,timeout=5)
    def test_fixed_serve_requires_all_security_flags(self):
        result=self.run_entry('serve');self.assertEqual(result.returncode,0,result.stderr)
        args=result.stdout.splitlines()
        self.assertEqual(args[0],'serve')
        for name in ('--pilot','--monitor-spki-sha256','--acl','--client-ca','--security-state','--witness-approval','--witness-public-key','--witness-origin-id','--resource-guard','--controlled-network'):
            self.assertIn(name,args)
    def test_refuses_absent_config_same_pin_and_extra_flags(self):
        for env in ({},{**self.env,'ARF_CONTROLLED_NETWORK':'0'},{**self.env,'ARF_MONITOR_SPKI_SHA256':'1'*64},{**self.env,'ARF_SERVER_SPKI_SHA256':'x'}):
            self.assertNotEqual(self.run_entry('serve',env=env).returncode,0)
        self.assertNotEqual(self.run_entry('serve','--bind','127.0.0.1').returncode,0)
    def test_probe_keeps_local_pinned_identity_and_no_automatic_restart_budget(self):
        result=self.run_entry('probe');self.assertEqual(result.returncode,0,result.stderr)
        args=result.stdout.splitlines();self.assertEqual(args[0],'pilot-status')
        self.assertIn('https://localhost:8443',args)
        self.assertEqual(args[args.index('--min-witness-events')+1],'0')
        self.assertIn('1'*64,args)
