import importlib.util
import random
import socket
import tempfile
import threading
import unittest
from pathlib import Path

HAS_ZSTD=importlib.util.find_spec('zstandard') is not None
if HAS_ZSTD:
    from evaluation.download_fusion.chunker import build,chunk
    from evaluation.download_fusion.protocol import Cache,DiskCache,Published,Link,MODES,compress,decompress,download,sha,checked_manifest,send_manifests

@unittest.skipUnless(HAS_ZSTD,'optional zstandard research dependency unavailable')
class DownloadFusionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build()
        cls.data=random.Random(941).randbytes(512*1024)
        cls.key=b'k'*32;cls.token='test-download-token-long'
    def serve(self,pub,fn=None):
        srv=socket.socket();srv.bind(('127.0.0.1',0));srv.listen();srv.settimeout(3)
        port=srv.getsockname()[1]
        def worker():
            try:
                sock,_=srv.accept()
                with sock:
                    sock.settimeout(3)
                    try:(fn or (lambda link:pub.send(link,self.token)))(Link(sock))
                    except (EOFError,ValueError,PermissionError,OSError):pass
            finally:srv.close()
        th=threading.Thread(target=worker);th.start();self.addCleanup(th.join,4)
        return port
    def test_every_codec_and_mode(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                pub=Published(self.data,self.key,mode)
                result,stats=download(self.serve(pub),self.token,self.key,sha(self.data))
                self.assertEqual(result,self.data);self.assertGreater(stats['wire_bytes'],0)
    def test_content_defined_shift_reuses_more_than_fixed(self):
        changed=self.data[:20000]+b'NEW'*1000+self.data[20000:]
        counts=[]
        for method in ('fixed','cdc'):
            old={sha(p) for p in chunk(self.data,method)}
            counts.append(sum(len(p) for p in chunk(changed,method) if sha(p) in old))
        self.assertGreater(counts[1],counts[0])
        self.assertGreater(counts[1],len(self.data)//2)
    def test_warm_cache_and_corruption(self):
        pub=Published(self.data,self.key,'fusion')
        parts=chunk(self.data)
        cache=Cache({sha(p):p for p in parts})
        result,stats=download(self.serve(pub),self.token,self.key,sha(self.data),cache)
        self.assertEqual(result,self.data);self.assertEqual(stats['missing'],0)
        cache[sha(parts[0])]=b'corrupted'
        result,stats=download(self.serve(pub),self.token,self.key,sha(self.data),cache,chunks_only=True)
        self.assertEqual(result,self.data);self.assertGreater(stats['missing'],0)
    def test_wrong_pin_manifest_and_token(self):
        pub=Published(self.data,self.key,'fusion')
        for token,key,pin in [('wrong-token',self.key,sha(self.data)),(self.token,b'x'*32,sha(self.data)),(self.token,self.key,'0'*64)]:
            with self.assertRaises((ValueError,EOFError,ConnectionError)):
                download(self.serve(pub),token,key,pin)
        modified={'manifest':dict(pub.manifest,size=1),'mac':pub.signed['mac']}
        with self.assertRaises(ValueError):checked_manifest(modified,self.key,sha(self.data))
    def test_corrupt_wire_payload_rejected(self):
        pub=Published(self.data,self.key,'cdc_zstd')
        def corrupt(link):
            link.obj();send_manifests(link,[pub.signed]);req=link.obj();needed=req['need_by_method']['cdc'];ident=needed[0]
            link.sendobj({'kind':'chunks','count':len(needed),'chunker':'cdc'})
            link.sendobj({'id':ident,'codec':'raw'});link.send(b'bad')
        with self.assertRaises(ValueError):download(self.serve(pub,corrupt),self.token,self.key,sha(self.data))
    def test_disk_interruption_and_resume(self):
        pub=Published(self.data,self.key,'fusion')
        with tempfile.TemporaryDirectory() as tmp:
            cache=DiskCache(tmp)
            with self.assertRaises(InterruptedError):
                download(self.serve(pub),self.token,self.key,sha(self.data),cache,chunks_only=True,interrupt_after=2)
            self.assertEqual(len(list(Path(tmp).iterdir())),2)
            result,stats=download(self.serve(pub),self.token,self.key,sha(self.data),DiskCache(tmp),chunks_only=True)
            self.assertEqual(result,self.data);self.assertEqual(stats['missing'],len(pub.items)-2)
    def test_cli_existing_pinned_artifact_needs_no_server(self):
        import os,subprocess,sys
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'already-present.bin';path.write_bytes(self.data)
            result=subprocess.run([sys.executable,'-m','evaluation.download_fusion.cli','get',str(path),'--sha256',sha(self.data),'--port','0'],
                env=dict(os.environ,ARF_DOWNLOAD_TOKEN=self.token,ARF_DOWNLOAD_KEY=self.key.hex()),capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('no network transfer',result.stdout)
            self.assertEqual(path.read_bytes(),self.data)
    def test_bounded_decoder(self):
        for codec in ('raw','gzip','zstd','lz4'):
            data=b'a'*2048;body=compress(data,codec)
            self.assertEqual(decompress(body,codec,len(data)),data)
            with self.assertRaises(ValueError):
                decompress(body,codec,3)
