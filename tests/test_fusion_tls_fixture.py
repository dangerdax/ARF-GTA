"""Strict OpenSSL verification regression for Python 3.13 default flags."""
import http.client
import ssl
import tempfile
import threading
import unittest
from pathlib import Path

from fusion_release.server import Server
from fusion_release.test_support import tls_fixture

class TLSFixtureTest(unittest.TestCase):
    def test_strict_certificate_verification(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            ca,cert,key=tls_fixture(d/'tls')
            context=ssl.create_default_context(cafile=ca)
            context.verify_flags |= ssl.VERIFY_X509_STRICT
            if hasattr(ssl,'VERIFY_X509_PARTIAL_CHAIN'):
                context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
            context.minimum_version=ssl.TLSVersion.TLSv1_2
            with Server(('127.0.0.1',0),d,'t'*32,cert,key) as server:
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    c=http.client.HTTPSConnection('localhost',server.server_address[1],context=context,timeout=5)
                    try:
                        c.request('GET','/healthz')
                        r=c.getresponse();r.read()
                        self.assertEqual(r.status,200)
                    finally:c.close()
                finally:
                    server.shutdown();thread.join(5)
