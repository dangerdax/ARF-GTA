import copy
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from fusion_release.chunks import build
from fusion_release.client import HTTPS
from fusion_release.metadata import IntegrityError
from fusion_release.pilot import probe,validate_status
from fusion_release.resource_guard import GuardConfig
from fusion_release.server import Server
from test_witness_origin import WitnessFixture

class PilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):build()
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.f=WitnessFixture(tmp.name,capacity=4);self.addCleanup(self.f.stop)
    def options(self):
        f=self.f
        return dict(access_file=f.acl,client_ca=f.client_ca,security_state_path=f.state,
            audit_capacity=f.capacity,witness_approval=f.approval,witness_public_key=f.witness_pub,
            witness_origin_id='witness-lab',resource_config=GuardConfig(max_pending=4),
            pilot_monitor_pin=f.pins['new'])
    def start(self,**options):
        f=self.f;opts=self.options();opts.update(options)
        f.server=Server(('127.0.0.1',0),f.store,None,f.cert,f.key,**opts)
        f.thread=threading.Thread(target=f.server.serve_forever,daemon=True);f.thread.start()
        f.origin=f'https://localhost:{f.server.server_address[1]}'
    def request(self,who='new',path='/statusz',headers=None,origin=None):
        f=self.f;cert,key=f.clients[who]
        client=HTTPS(origin or f.origin,f.token,f.ca,tls_spki_pin=f.pin,client_cert=cert,client_key=key)
        try:
            response=client.request(path,headers);return response.status,response.read(),dict(response.getheaders())
        finally:client.close()
    def probe(self,minimum=0,who='new'):
        f=self.f;c,k=f.clients[who]
        return probe(f.origin,f.ca,c,k,f.pin,min_witness_events=minimum)
    def test_incomplete_pilot_rejected_before_listen(self):
        f=self.f
        for overrides in ({'resource_config':None},{'witness_approval':None,'witness_public_key':None,'witness_origin_id':None},
                          {'pilot_monitor_pin':'not-a-pin'}):
            opts=self.options();opts.update(overrides)
            with self.assertRaises(ValueError):Server(('127.0.0.1',0),f.store,None,f.cert,f.key,**opts)
    def test_pilot_preflight_private_paths_and_store(self):
        f=self.f
        for path in (Path(f.key),f.acl,f.state):
            mode=path.stat().st_mode&0o777
            path.chmod(0o644)
            try:
                with self.assertRaises(ValueError):
                    Server(('127.0.0.1',0),f.store,None,f.cert,f.key,**self.options())
            finally:path.chmod(mode)
        f.d.chmod(0o755)
        try:
            with self.assertRaises(ValueError):
                Server(('127.0.0.1',0),f.store,None,f.cert,f.key,**self.options())
        finally:f.d.chmod(0o700)
        with self.assertRaises(ValueError):
            Server(('127.0.0.1',0),f.d/'absent',None,f.cert,f.key,**self.options())
    def test_nonloopback_status_rejected(self):
        self.start()
        # Exercise the actual TLS request path with a simulated non-loopback
        # source, without binding or contacting an external network.
        with patch('fusion_release.server.ipaddress.ip_address',return_value=type('IP',(),{'is_loopback':False})()):
            self.assertEqual(self.request()[:2],(404,b''))
    def test_monitor_snapshot_and_transfer(self):
        f=self.f;self.start()
        self.assertEqual(f.request(),(200,f.src.read_bytes()))
        status,data,headers=self.request();self.assertEqual(status,200)
        self.assertEqual(headers['Cache-Control'],'no-store')
        obj=validate_status(json.loads(data),200)
        self.assertEqual(obj['remaining_witness_events'],4)
        self.assertEqual(set(obj['audit']),{'observed','persisted','suppressed','storage_failures'})
        for secret in (f.token,f.pins['old'],f.pins['new'],f.rel['release_id'],str(f.d)):
            self.assertNotIn(secret.encode(),data)
    def test_wrong_cert_and_spoofed_headers_denied(self):
        self.start()
        self.assertEqual(self.request('old',headers={'X-Client-SPKI':self.f.pins['new']})[:2],(404,b''))
        self.assertEqual(self.f.request('new'),(401,b''))
        with self.assertRaises(OSError):self.probe(who='old')
    def test_pilot_status_disabled_without_profile(self):
        self.start(pilot_monitor_pin=None)
        self.assertEqual(self.request()[:2],(404,b''))
    def test_budget_warning_is_not_service_failure(self):
        self.start();f=self.f
        for _ in range(4):self.assertTrue(f.server.security_state.record('AUTH_DENIED'))
        result,code=self.probe(1);self.assertEqual(code,5)
        self.assertTrue(result['ready']);self.assertTrue(result['witness_budget_warning'])
        self.assertEqual(result['remaining_witness_events'],0)
        self.assertEqual(f.request(),(200,f.src.read_bytes()))
        self.assertEqual(self.probe(0)[1],0)
    def test_live_schema_corruption_and_latched_audit_report_unready(self):
        self.start();f=self.f
        with sqlite3.connect(f.state) as db:db.execute('CREATE TABLE injected (id INTEGER)')
        result,code=self.probe();self.assertEqual(code,4)
        self.assertFalse(result['ready']);self.assertIsNone(result['remaining_witness_events'])
        self.assertEqual(f.request(),(503,b''))
        self.assertEqual(self.probe()[1],4)
    def test_audit_latch_reported_even_if_data_route_denied(self):
        self.start();f=self.f
        with patch.object(f.server.security_state,'record',side_effect=OSError('fixture')):
            self.assertEqual(f.request(token='0'*64),(503,b''))
        result,code=self.probe()
        self.assertEqual(code,4);self.assertEqual(result['audit']['storage_failures'],1)
        self.assertEqual(f.request(),(503,b''))
    def test_status_parser_rejects_invalid_shapes(self):
        self.start();result,_=self.probe();result.pop('witness_budget_warning')
        for key,value in [('ready','yes'),('remaining_witness_events',-1),('audit',{}),('resources',{}),('uptime_seconds',True)]:
            bad=copy.deepcopy(result);bad[key]=value
            with self.assertRaises(IntegrityError):validate_status(bad,200)
        bad=copy.deepcopy(result);bad['resources']['active']+=1
        with self.assertRaises(IntegrityError):validate_status(bad,200)
        with self.assertRaises(IntegrityError):validate_status(result,503)
    def test_cli_status_and_strict_pilot_flag(self):
        f=self.f;self.start();cert,key=f.clients['new']
        args=[sys.executable,'-m','fusion_release.cli','pilot-status','--origin',f.origin,'--ca',f.ca,'--client-cert',cert,'--client-key',key,'--tls-spki-sha256',f.pin]
        p=subprocess.run(args+['--min-witness-events','0'],capture_output=True,text=True,timeout=10)
        self.assertEqual(p.returncode,0,p.stderr);self.assertTrue(json.loads(p.stdout)['ready'])
        p=subprocess.run(args,capture_output=True,text=True,timeout=10)
        self.assertEqual(p.returncode,5)
        p=subprocess.run([sys.executable,'-m','fusion_release.cli','serve','--root',str(f.store),'--cert',f.cert,'--tls-key',f.key,'--pilot'],capture_output=True,text=True,timeout=10)
        self.assertEqual(p.returncode,2)
