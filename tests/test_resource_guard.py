import http.client
import io
import os
import random
import socket
import ssl
import tempfile
import threading
import time
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from fusion_release.resource_guard import GuardConfig,HeadRejected,read_head,ResourceGuard
from fusion_release.server import Server
from fusion_release.chunks import build
from test_witness_origin import WitnessFixture

def wait_for(pred,seconds=4):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        if pred():return True
        time.sleep(.01)
    return bool(pred())

class HeadTests(unittest.TestCase):
    def setUp(self):
        self.config=GuardConfig(max_pending=2,max_head_bytes=512,max_line_bytes=128,max_fields=6)
    def parse(self,b):return read_head(io.BytesIO(b),self.config)
    def test_narrow_profile_and_pipeline_boundary(self):
        b=b'GET /healthz HTTP/1.1\r\nHost: localhost\r\nContent-Length: 0\r\n\r\n'
        f=io.BytesIO(b+b'NEXT')
        self.assertEqual(read_head(f,self.config),(b'GET /healthz HTTP/1.1\r\n',b'Host: localhost\r\nContent-Length: 0\r\n\r\n'))
        self.assertEqual(f.read(),b'NEXT')
        self.assertIsNone(self.parse(b''))
    def test_ambiguous_or_unsupported_head_matrix(self):
        base=b'GET /healthz HTTP/1.1\r\n'
        bad=[base+b'\r\n',base+b'Host: a\r\nhost: b\r\n\r\n',base+b'Host :a\r\n\r\n',
             base+b'Host: a\r\n X: b\r\n\r\n',base+b'Host: a\r\nTransfer-Encoding: chunked\r\n\r\n',
             base+b'Host: a\r\nContent-Length: 1\r\n\r\n',base+b'Host: a\r\nContent-Length: 00\r\n\r\n',
             base+b'Host: a\r\nExpect: 100-continue\r\n\r\n',base+b'Host: a\r\nRange: bytes=0-1\r\nRange: bytes=2-3\r\n\r\n',
             b'POST /healthz HTTP/1.1\r\nHost: a\r\n\r\n',b'GET //healthz HTTP/1.1\r\nHost: a\r\n\r\n',
             b'GET /healthz HTTP/1.0\r\nHost: a\r\n\r\n',b'GET /healthz HTTP/1.1\nHost: a\n\n',
             base+b'Host: a\x00b\r\n\r\n',base+b'Host: a\r\n']
        for x in bad:
            with self.subTest(head=x),self.assertRaises(HeadRejected) as c:self.parse(x)
            self.assertEqual(c.exception.status,400)
    def test_bounds_line_count_total(self):
        base=b'GET /healthz HTTP/1.1\r\nHost: a\r\n'
        for x in [base+b'X: '+b'z'*128+b'\r\n\r\n',
                  base+b''.join(('X-%d: a\r\n'%i).encode() for i in range(7))+b'\r\n',
                  base+b''.join(('X-%d: '%i).encode()+b'z'*100+b'\r\n' for i in range(5))+b'\r\n']:
            with self.assertRaises(HeadRejected) as c:self.parse(x)
            self.assertEqual(c.exception.status,431)
    def test_seeded_parser_mutations_bounded(self):
        seed=b'GET /healthz HTTP/1.1\r\nHost: localhost\r\nContent-Length: 0\r\n\r\n'
        rng=random.Random(18001)
        for _ in range(1500):
            x=bytearray(seed);x[rng.randrange(len(x))]^=1<<rng.randrange(8)
            try:
                line,headers=self.parse(bytes(x))
                self.assertTrue(line.startswith(b'GET /'));self.assertTrue(line.endswith(b' HTTP/1.1\r\n'))
                self.assertLessEqual(len(line)+len(headers),self.config.max_head_bytes)
                self.assertTrue(headers.endswith(b'\r\n\r\n'))
            except HeadRejected as e:self.assertIn(e.status,(400,431))
    def test_configuration_bounds(self):
        for kw in (dict(max_pending=0),dict(header_seconds=float('nan')),dict(response_seconds=True),dict(max_line_bytes=8192,max_head_bytes=512),dict(max_fields=101)):
            with self.assertRaises(ValueError):GuardConfig(**kw)

class LeaseTests(unittest.TestCase):
    def test_deadline_and_phase_reentry_no_renewal(self):
        cfg=GuardConfig(max_pending=1,handshake_seconds=.3,header_seconds=.3,response_seconds=.3,max_requests=2)
        guard=ResourceGuard(cfg,2);self.addCleanup(guard.close)
        a,b=socket.socketpair();self.addCleanup(a.close);self.addCleanup(b.close)
        c,d=socket.socketpair();self.addCleanup(c.close);self.addCleanup(d.close)
        x=guard.admit(a);self.assertIsNone(guard.admit(c))
        self.assertTrue(guard.begin_headers(x));deadline=x.deadline
        self.assertTrue(guard.begin_headers(x));self.assertEqual(x.deadline,deadline)
        self.assertTrue(guard.begin_response(x))
        y=guard.admit(c);self.assertIsNotNone(y)
        self.assertFalse(guard.begin_headers(x))
        guard.release(y)
        self.assertTrue(guard.begin_headers(x));self.assertTrue(guard.begin_response(x))
        self.assertFalse(guard.begin_headers(x))
        self.assertTrue(wait_for(lambda:guard.stats()['response_deadlines']==1))
        self.assertEqual(b.recv(1),b'')
        guard.release(x);guard.release(x);self.assertEqual(guard.stats()['active'],0)
        self.assertEqual(guard.stats()['finished'],2)
    def test_shutdown_releases_raw_socket_without_owning_fd(self):
        guard=ResourceGuard(GuardConfig(max_pending=1,handshake_seconds=.2),1)
        a,b=socket.socketpair()
        try:
            x=guard.admit(a);self.assertTrue(wait_for(lambda:guard.stats()['handshake_deadlines']==1))
            self.assertEqual(b.recv(1),b'');self.assertGreaterEqual(a.fileno(),0)
            guard.release(x);self.assertEqual(guard.stats()['pending'],0)
        finally:guard.close();a.close();b.close()

class GuardedFixture(WitnessFixture):
    def start(self,witnessed=True,guarded=True,config=None):
        kwargs=dict(witness_approval=self.approval,witness_public_key=self.witness_pub,witness_origin_id='witness-lab') if witnessed else {}
        if guarded:kwargs['resource_config']=config or GuardConfig(max_pending=2,handshake_seconds=.5,header_seconds=.5,response_seconds=3,max_requests=4)
        self.server=Server(('127.0.0.1',0),self.store,None,self.cert,self.key,max_connections=4,timeout_seconds=2,
            access_file=self.acl,client_ca=self.client_ca,security_state_path=self.state,audit_capacity=self.capacity,**kwargs)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.origin=f'https://localhost:{self.server.server_address[1]}'
    def raw(self):
        return socket.create_connection(('127.0.0.1',self.server.server_address[1]),timeout=2)
    def tls(self,who='old'):
        context=ssl.create_default_context(cafile=self.ca)
        context.load_cert_chain(*self.clients[who])
        sock=context.wrap_socket(self.raw(),server_hostname='localhost');sock.settimeout(2);return sock
    def head(self,token=None):
        token=self.token if token is None else token
        return (f'GET /v1/releases/{self.rel["release_id"]}/artifact HTTP/1.1\r\nHost: localhost\r\nAuthorization: Bearer {token}\r\n').encode()
    def read_response(self,sock):
        r=http.client.HTTPResponse(sock);r.begin();body=r.read();return r.status,body,r.getheader('Connection')

class GuardedOriginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):build()
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.f=GuardedFixture(tmp.name);self.addCleanup(self.f.stop)
    def test_guarded_exact_artifact_and_scope(self):
        f=self.f;f.start()
        self.assertEqual(f.request(),(200,f.src.read_bytes()))
        self.assertEqual(f.request('new'),(401,b''))
        self.assertEqual(f.request(token='a'*64),(401,b''))
        self.assertTrue(wait_for(lambda:f.server.resource_stats()['active']==0))
    def test_pending_cap_and_handshake_recovery(self):
        f=self.f;f.start();s1=f.raw();s2=f.raw();self.addCleanup(s1.close);self.addCleanup(s2.close)
        self.assertTrue(wait_for(lambda:f.server.resource_stats()['pending']==2))
        r=f.raw();self.addCleanup(r.close)
        self.assertTrue(wait_for(lambda:f.server.resource_stats()['rejected_pending']>=1))
        self.assertEqual(r.recv(1),b'')
        self.assertTrue(wait_for(lambda:f.server.resource_stats()['handshake_deadlines']==2 and f.server.resource_stats()['active']==0))
        self.assertEqual(f.request(),(200,f.src.read_bytes()))
    def test_absolute_partial_header_recovery(self):
        f=self.f;f.start();s=f.tls();self.addCleanup(s.close)
        s.sendall(f.head()[:-2])
        start=time.monotonic()
        for _ in range(12):
            time.sleep(.08)
            try:s.sendall(b'x')
            except OSError:break
        self.assertTrue(wait_for(lambda:f.server.resource_stats()['header_deadlines']==1 and f.server.resource_stats()['active']==0))
        self.assertLess(time.monotonic()-start,2)
        self.assertEqual(f.request(),(200,f.src.read_bytes()))
    def test_ambiguous_and_overlimit_headers_fail_empty(self):
        f=self.f;f.start()
        for tail,status in [(b'Authorization: Bearer '+b'a'*64+b'\r\n\r\n',400),(b'Transfer-Encoding: chunked\r\n\r\n',400),(b'X: '+b'x'*5000+b'\r\n\r\n',431)]:
            with f.tls() as s:
                s.sendall(f.head()+tail)
                code,body,connection=f.read_response(s);self.assertEqual((code,body,connection),(status,b'','close'))
        self.assertEqual(f.request(),(200,f.src.read_bytes()))
        stats=f.server.resource_stats();self.assertEqual(stats['malformed_heads'],2);self.assertEqual(stats['oversize_heads'],1)
    def test_request_cap_close_and_reconnect(self):
        f=self.f;f.start(config=GuardConfig(max_pending=2,max_requests=2))
        with f.tls() as s:
            s.sendall(f.head()+b'\r\n');self.assertEqual(f.read_response(s)[:2],(200,f.src.read_bytes()))
            s.sendall(f.head()+b'\r\n');self.assertEqual(f.read_response(s),(200,f.src.read_bytes(),'close'))
            self.assertEqual(s.recv(1),b'')
        self.assertEqual(f.request(),(200,f.src.read_bytes()))
    def test_corrupt_nonregular_store_files_fail_without_blocking(self):
        f=self.f;f.start()
        root=f.store/f.rel['release_id']
        for name in ('manifest.json','artifact'):
            path=root/name;backup=root/(name+'.backup');path.rename(backup)
            try:
                os.mkfifo(path)
                start=time.monotonic()
                self.assertEqual(f.request(),(503,b''))
                self.assertLess(time.monotonic()-start,1.0)
            finally:path.unlink();backup.rename(path)
        self.assertEqual(f.request(),(200,f.src.read_bytes()))

    def test_pending_saturation_does_not_interrupt_admitted_response(self):
        f=self.f;f.start(config=GuardConfig(max_pending=2,handshake_seconds=1.5,response_seconds=3))
        from unittest.mock import patch
        from fusion_release.server import Handler
        entered=threading.Event();resume=threading.Event();orig=Handler.serve_release
        def hold(handler,*a):
            entered.set()
            if not resume.wait(2):raise OSError('fixture timeout')
            return orig(handler,*a)
        with patch.object(Handler,'serve_release',hold),ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(f.request)
            try:
                self.assertTrue(entered.wait(2))
                with f.raw(),f.raw():
                    self.assertTrue(wait_for(lambda:f.server.resource_stats()['pending']==2))
                    self.assertEqual(f.server.resource_stats()['active'],3)
                    with f.raw() as r:self.assertEqual(r.recv(1),b'')
                    resume.set()
                    self.assertEqual(future.result(timeout=2),(200,f.src.read_bytes()))
            finally:resume.set()
        self.assertTrue(wait_for(lambda:f.server.resource_stats()['active']==0))
        self.assertEqual(f.request(),(200,f.src.read_bytes()))

    def test_response_deadline_interrupts_socket_stall(self):
        f=self.f;f.start(config=GuardConfig(max_pending=2,response_seconds=.25))
        from unittest.mock import patch
        from fusion_release.server import Handler
        original=Handler.serve_release
        def delayed(handler,*a):
            # Stand-in for a slow backend: deadline closes socket, Python work can finish later.
            time.sleep(.55);return original(handler,*a)
        with patch.object(Handler,'serve_release',delayed):
            with f.tls() as s:
                s.sendall(f.head()+b'\r\n')
                self.assertEqual(s.recv(1),b'')
                self.assertTrue(wait_for(lambda:f.server.resource_stats()['response_deadlines']==1))
        self.assertTrue(wait_for(lambda:f.server.resource_stats()['active']==0))
        self.assertEqual(f.request(),(200,f.src.read_bytes()))

class BackpressureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):build()
    def test_unread_large_response_releases_slot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'big';source.write_bytes(b'R'*(16*1024*1024))
            f=GuardedFixture(root/'origin',source)
            try:
                f.start(config=GuardConfig(max_pending=2,response_seconds=.5))
                context=ssl.create_default_context(cafile=f.ca);context.load_cert_chain(*f.clients['old'])
                with socket.socket() as raw:
                    raw.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,4096)
                    raw.settimeout(3);raw.connect(('127.0.0.1',f.server.server_address[1]))
                    with context.wrap_socket(raw,server_hostname='localhost') as sock:
                        sock.sendall(f.head()+b'\r\n')
                        # Intentionally do not consume the body. The sender cannot fit 16 MiB in the socket window.
                        self.assertTrue(wait_for(lambda:f.server.resource_stats()['response_deadlines']==1 and f.server.resource_stats()['active']==0,3))
                with f.tls() as sock:
                    sock.sendall(f.head()+b'Range: bytes=0-0\r\n\r\n')
                    self.assertEqual(f.read_response(sock)[:2],(206,b'R'))
            finally:f.stop()
