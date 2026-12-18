import errno
import importlib.util
import json
import multiprocessing as mp
import os
import random
import ssl
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HAS=importlib.util.find_spec('cryptography') is not None
if HAS:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from fusion_release.chunks import build,iterate,BLOCK,sha,file_sha
    from fusion_release.metadata import canonical,digest,sign,verify,IntegrityError
    from fusion_release.store import publish
    from fusion_release.server import Server,parse_range,Handler
    from fusion_release.client import HTTPS,download
    from fusion_release.cache import State
    from fusion_release.test_support import tls_fixture


def killed_client(origin,token,ca,public_raw,info,output,state):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from fusion_release.client import download
    def kill_after_sync(_):os._exit(91)
    download(origin,token,ca,Ed25519PublicKey.from_public_bytes(public_raw),info['release_id'],info['sha256'],info['project'],info['version'],output,state,quota=0,on_durable_batch=kill_after_sync)

@unittest.skipUnless(HAS,'optional alpha signing dependency unavailable')
class ReleaseAlphaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):build()
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.store=self.root/'releases'
        self.private=Ed25519PrivateKey.generate();self.public=self.private.public_key()
        self.token='sandbox-token-long-enough-32-characters'
        self.ca,self.cert,self.tlskey=tls_fixture(self.root/'tls')
        self.data=random.Random(23).randbytes(3*BLOCK+1259)
        self.src=self.root/'source.bin';self.src.write_bytes(self.data)
        self.info=publish(self.store,self.src,'demo',1,self.private)
        self.server=None
        self.start_server()
        self.addCleanup(self.stop_server)
    def start_server(self):
        if self.server:self.stop_server()
        self.server=Server(('127.0.0.1',0),self.store,self.token,self.cert,self.tlskey,max_connections=12)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.origin=f'https://localhost:{self.server.server_address[1]}'
    def stop_server(self):
        if self.server:self.server.shutdown();self.server.server_close();self.thread.join(3);self.server=None
    def get(self,info=None,output=None,state=None,**kw):
        r=info or self.info
        return download(self.origin,self.token,self.ca,self.public,r['release_id'],r['sha256'],r['project'],r['version'],
            output or self.root/'output.bin',state or self.root/'state',quota=kw.pop('quota',4*BLOCK),**kw)
    def test_https_whole_and_ranges_exact(self):
        for whole in (False,True):
            path=self.root/f'output-{whole}.bin'
            result=self.get(output=path,whole=whole,quota=0)
            self.assertEqual(path.read_bytes(),self.data)
            self.assertEqual(result['downloaded_bytes'],len(self.data))
            self.assertEqual(result['layout'],'whole' if whole else 'whole-cold')
    def test_previous_release_and_streaming_restart(self):
        output=self.root/'output.bin';self.get(output=output)
        old=self.data
        changed=bytearray(old);changed[100:200]=b'X'*100
        self.src.write_bytes(changed)
        info=publish(self.store,self.src,'demo',2,self.private)
        self.stop_server();self.start_server()
        stats=self.get(info,output)
        self.assertEqual(output.read_bytes(),bytes(changed))
        self.assertGreater(stats['reused_bytes'],BLOCK)
        self.assertLess(stats['downloaded_bytes'],len(changed))
        with self.assertRaises(IntegrityError):self.get(self.info,output)
        self.assertEqual(output.read_bytes(),bytes(changed))
    def test_durable_partial_resume(self):
        # >8 MiB prevents the coalescer from fetching the entire object at once.
        data=random.Random(41).randbytes(10*BLOCK)
        self.src.write_bytes(data);info=publish(self.store,self.src,'resume',1,self.private)
        output=self.root/'resume.bin';output.write_bytes(b'previous good output')
        with self.assertRaises(InterruptedError):self.get(info,output,quota=0,stop_after_batches=1)
        self.assertEqual(output.read_bytes(),b'previous good output')
        self.stop_server();self.start_server()
        stats=self.get(info,output,quota=0)
        self.assertEqual(output.read_bytes(),data)
        self.assertGreater(stats['reused_bytes'],0)
        self.assertLess(stats['downloaded_bytes'],len(data))
    def test_abrupt_client_exit_and_resume(self):
        from cryptography.hazmat.primitives import serialization
        data=random.Random(82).randbytes(12*BLOCK);self.src.write_bytes(data)
        info=publish(self.store,self.src,'crash',1,self.private)
        output=self.root/'crash.bin';output.write_bytes(b'old')
        state=self.root/'crashstate'
        raw=self.public.public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        p=mp.get_context('spawn').Process(target=killed_client,args=(self.origin,self.token,self.ca,raw,info,output,state))
        p.start();p.join(30)
        if p.is_alive():p.kill();p.join();self.fail('child timeout')
        self.assertEqual(p.exitcode,91);self.assertEqual(output.read_bytes(),b'old')
        stats=self.get(info,output,state,quota=0)
        self.assertEqual(output.read_bytes(),data);self.assertGreater(stats['reused_bytes'],0)
    def test_injected_partial_disk_full_preserves_output_and_recovers(self):
        output=self.root/'output.bin';output.write_bytes(b'previous intact')
        actual_fsync=os.fsync
        def fail_partial(fd):
            if '/.arf-part-' in os.readlink(f'/proc/self/fd/{fd}'):
                raise OSError(errno.ENOSPC,'injected partial-file disk exhaustion')
            return actual_fsync(fd)
        with patch('fusion_release.client.os.fsync',side_effect=fail_partial):
            with self.assertRaises(OSError) as exc:self.get(output=output,quota=0)
            self.assertEqual(exc.exception.errno,errno.ENOSPC)
        self.assertEqual(output.read_bytes(),b'previous intact')
        self.get(output=output,quota=0)
        self.assertEqual(output.read_bytes(),self.data)
    def test_explicit_range_unsupported_fallback(self):
        class NoRange(Handler):
            def do_GET(self):
                if 'Range' in self.headers:del self.headers['Range']
                super().do_GET()
        self.server.RequestHandlerClass=NoRange
        (self.root/'output.bin').write_bytes(b'previous')
        result=self.get(quota=0)
        self.assertEqual(result['layout'],'whole-fallback')
        self.assertEqual((self.root/'output.bin').read_bytes(),self.data)
    def test_conflicting_same_release_version_denied(self):
        self.get(quota=0)
        self.src.write_bytes(b'conflicting release')
        info=publish(self.store,self.src,'demo',1,self.private)
        with self.assertRaises(IntegrityError):self.get(info,quota=0)
        self.assertEqual((self.root/'output.bin').read_bytes(),self.data)
    def test_bad_tls_auth_signer_and_pins(self):
        bad=HTTPS(self.origin,'wrong-token',self.ca)
        try:
            with self.assertRaises(IntegrityError):bad.manifest('/v1/releases/'+self.info['release_id'])
        finally:bad.close()
        untrusted=HTTPS(self.origin,self.token,None,retries=0)
        try:
            with self.assertRaises(ssl.SSLError):untrusted.manifest('/v1/releases/'+self.info['release_id'])
        finally:untrusted.close()
        wrong_signer=Ed25519PrivateKey.generate().public_key()
        with self.assertRaises(IntegrityError):
            download(self.origin,self.token,self.ca,wrong_signer,self.info['release_id'],self.info['sha256'],'demo',1,self.root/'bad.bin',self.root/'badstate')
        with self.assertRaises(IntegrityError):self.get(dict(self.info,sha256='0'*64))
        self.assertFalse((self.root/'bad.bin').exists())
    def test_expired_and_malformed_signed_metadata(self):
        envelope=(self.store/self.info['release_id']/'manifest.json').read_bytes()
        m=json.loads(envelope)['signed']
        with self.assertRaises(IntegrityError):
            verify(envelope,self.public,self.info['release_id'],self.info['sha256'],'demo',1,now=m['expires'])
        m['layouts']['fixed'][0][0]=1
        forged=sign(m,self.private)
        with self.assertRaises(IntegrityError):
            verify(forged,self.public,digest(canonical(m)),self.info['sha256'],'demo',1)
        tampered=bytearray(envelope);tampered[-3]^=1
        with self.assertRaises(IntegrityError):verify(bytes(tampered),self.public,self.info['release_id'],self.info['sha256'],'demo',1)
    def test_corrupted_origin_never_replaces_output(self):
        output=self.root/'retained.bin';output.write_bytes(b'known good')
        f=self.store/self.info['release_id']/'artifact'
        with f.open('r+b') as w:w.seek(100);w.write(b'corrupt')
        with self.assertRaises(IntegrityError):self.get(output=output,quota=0)
        self.assertEqual(output.read_bytes(),b'known good')
    def test_single_ranges_standard_semantics_and_if_match(self):
        self.assertEqual(parse_range('bytes=-10',100),(90,99,True))
        self.assertEqual(parse_range('bytes=10-',100),(10,99,True))
        self.assertEqual(parse_range('bytes=5-1000',100),(5,99,True))
        net=HTTPS(self.origin,self.token,self.ca)
        try:
            p='/v1/releases/'+self.info['release_id']+'/artifact'
            for header,expected in [({'Range':'bytes=99999999-'},416),({'If-Match':'"wrong"'},412)]:
                response=net.request(p,header);self.assertEqual(response.status,expected);response.read();net.close()
        finally:net.close()
    def test_cache_quota_and_corruption(self):
        state=State(self.root/'cache',2*BLOCK)
        try:
            for i in range(3):
                data=bytes([i])*BLOCK;state.put(sha(data),data)
            paths=list(state.objects.iterdir())
            self.assertLessEqual(sum(p.stat().st_size for p in paths),2*BLOCK)
            p=paths[0];p.write_bytes(b'x'*BLOCK)
            self.assertIsNone(state.get(p.name,BLOCK))
        finally:state.close()
        state=State(self.root/'cache',BLOCK)
        try:self.assertLessEqual(sum(p.stat().st_size for p in state.objects.iterdir()),BLOCK)
        finally:state.close()
    def test_concurrent_clients(self):
        def fetch(i):
            path=self.root/f'client-{i}.bin'
            self.get(output=path,state=self.root/f'state-{i}',quota=0)
            return file_sha(path)
        with ThreadPoolExecutor(max_workers=6) as pool:
            self.assertEqual(list(pool.map(fetch,range(6))),[self.info['sha256']]*6)
    def test_immutable_manifest_id_and_chunk_streaming(self):
        # CDC over multiple read boundaries matches exact byte coverage.
        data=random.Random(8).randbytes(11*BLOCK)
        self.src.write_bytes(data)
        with self.src.open('rb') as f:
            rows=list(iterate(f,'cdc'))
        self.assertEqual(b''.join(b for _,b in rows),data)
        self.assertEqual(rows[0][0],0)
        self.assertEqual(rows[-1][0]+len(rows[-1][1]),len(data))
        from fusion_release.chunks import _split
        self.assertEqual([off+len(b) for off,b in rows],_split(data))
        orig=self.store/self.info['release_id']/'artifact'
        self.assertEqual(orig.read_bytes(),self.data)
