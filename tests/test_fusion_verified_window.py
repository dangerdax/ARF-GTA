"""Release/5 a9 verification and publication economy regressions."""
import io
import json
import random
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import zstandard as zstd
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fusion_release.reference import _verify_dictionary,_decode_verified_reference,decode_reference,dictionary,LEVEL
from fusion_release.segments import WINDOW,make_segments,_unlikely_tiny_patch
from fusion_release.chunks import BLOCK,sha,file_sha,build
from fusion_release.store import publish
from fusion_release.metadata import IntegrityError,canonical
from fusion_release.client import download,HTTPS
from fusion_release.access import new_token,token_digest
from fusion_release.server import Server
from fusion_release.test_support import tls_fixture

class VerifiedDictionaryTest(unittest.TestCase):
    def test_exact_binding_and_fail_closed(self):
        base=random.Random(32).randbytes(WINDOW)
        target=base[:12345]+b'newdata'+base[12352:]
        frame=zstd.ZstdCompressor(level=LEVEL,dict_data=dictionary(base)).compress(target)
        info={'base_size':len(base),'base_sha256':sha(base),'size':len(frame),'sha256':sha(frame)}
        proof=_verify_dictionary(base,len(base),info['base_sha256'])
        self.assertIsNotNone(proof)
        self.assertEqual(_decode_verified_reference(proof,frame,info,len(target),sha(target)),target)
        self.assertEqual(decode_reference(base,frame,info,len(target),sha(target)),target)
        self.assertIsNone(_verify_dictionary(bytearray(base),len(base),info['base_sha256']))
        self.assertIsNone(_verify_dictionary(base,len(base)-1,info['base_sha256']))
        self.assertIsNone(_verify_dictionary(base,len(base),'0'*64))
        for bad in (None,base,{'_data':base,'_digest':info['base_sha256']}):
            with self.assertRaises(IntegrityError):_decode_verified_reference(bad,frame,info,len(target),sha(target))
        for wrong in ({**info,'base_sha256':'0'*64},{**info,'base_size':len(base)-1},{**info,'sha256':'0'*64},{**info,'size':len(frame)-1}):
            with self.assertRaises(IntegrityError):_decode_verified_reference(proof,frame,wrong,len(target),sha(target))
        with self.assertRaises(IntegrityError):_decode_verified_reference(proof,bytes([frame[0]^1])+frame[1:],info,len(target),sha(target))
        with self.assertRaises(IntegrityError):_decode_verified_reference(proof,frame,info,len(target),'0'*64)
        with self.assertRaises(AttributeError):proof._data=target
        with self.assertRaises(AttributeError):del proof._digest
        with self.assertRaises(AttributeError):proof.__init__(target,len(target),sha(target))
    def test_one_base_hash_only(self):
        base=random.Random(9).randbytes(WINDOW);target=b'X'+base[1:]
        frame=zstd.ZstdCompressor(level=LEVEL,dict_data=dictionary(base)).compress(target)
        info={'base_size':len(base),'base_sha256':sha(base),'size':len(frame),'sha256':sha(frame)}
        with patch('fusion_release.reference.sha',wraps=sha) as digest:
            proof=_verify_dictionary(base,len(base),info['base_sha256'])
            self.assertEqual(_decode_verified_reference(proof,frame,info,len(target),sha(target)),target)
            self.assertEqual(sum(a.args[0] is base for a in digest.call_args_list),1)

class PublicationEconomyTest(unittest.TestCase):
    def test_tiny_anchor_filter_preserves_relevant_and_non_tiny(self):
        base=random.Random(1).randbytes(WINDOW);data=b'target text here!'*(WINDOW//17)
        self.assertTrue(_unlikely_tiny_patch(base,data,128))
        self.assertFalse(_unlikely_tiny_patch(base,data,WINDOW))
        self.assertFalse(_unlikely_tiny_patch(data+b'!',data,128))
    def test_prefilter_and_budget_still_verify_entire_prior_and_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);b=d/'base';b.mkdir();t=d/'target';t.mkdir()
            payload=random.Random(3).randbytes(3*WINDOW);target=b'Z'*(3*WINDOW)
            (b/'artifact').write_bytes(payload);(t/'artifact').write_bytes(target)
            manifest={'sha256':sha(payload),'size':len(payload),'version':1};stats={}
            info,status=make_segments(t,b,manifest,'1'*64,len(target),sha(target),{'whole':{'size':100}},8,prefilter=True,stats=stats)
            self.assertIsNone(info);self.assertEqual(status,'insufficient-segment-savings');self.assertTrue(stats['budget_aborted'])
            self.assertEqual(stats['patch_attempts'],0);self.assertFalse((t/'pack-segments').exists())
            # Corrupt last window, after monotone pruning has already occurred.
            with (b/'artifact').open('r+b') as f:f.seek(-1,2);f.write(bytes([payload[-1]^1]))
            with self.assertRaises(IntegrityError):make_segments(t,b,manifest,'1'*64,len(target),sha(target),{'whole':{'size':100}},8,prefilter=True)
            (t/'pack-segments').unlink();(b/'artifact').write_bytes(payload)
            with (t/'artifact').open('r+b') as f:f.seek(-1,2);f.write(b'X')
            with self.assertRaises(IntegrityError):make_segments(t,b,manifest,'1'*64,len(target),sha(target),{'whole':{'size':100}},8,prefilter=True)

class InstalledWindowTest(unittest.TestCase):
    def test_old_install_shortcut_and_retry_are_exact(self):
        build()
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);store=d/'store';old=d/'old';new=d/'new';out=d/'out';state=d/'state'
            b=random.Random(7).randbytes(2*WINDOW);n=b[:1234]+b'delta'+b[1239:]
            old.write_bytes(b);new.write_bytes(n);signer=Ed25519PrivateKey.generate()
            v1=publish(store,old,'verified-window',1,signer)
            v2=publish(store,new,'verified-window',2,signer,window_base_release=v1['release_id'])
            self.assertEqual(v2['schema'],'arf-release/5')
            token=new_token();acl=d/'acl';acl.write_bytes(canonical({'schema':'arf-acl/1','generation':1,'clients':[{'id':'test','token_sha256':token_digest(token),'release_ids':[v1['release_id'],v2['release_id']],'expires':int(time.time())+600,'concurrency':1,'requests_per_minute':10000}]}));acl.chmod(0o600)
            ca,cert,key=tls_fixture(d/'tls')
            with Server(('127.0.0.1',0),store,None,cert,key,access_file=acl,tcp_nodelay=True) as server:
                thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                try:
                    def get(v,**options):
                        return download(f'https://localhost:{server.server_address[1]}',token,ca,signer.public_key(),v['release_id'],v['sha256'],'verified-window',v['version'],out,state,quota=0,**options)
                    get(v1,strategy='whole')
                    # Installed old data is corrupt; old accepted record is only a
                    # performance hint, per-window digest still triggers raw fallback.
                    with out.open('r+b') as f:f.seek(0);f.write(b'broken')
                    with patch('fusion_release.client.file_sha',wraps=file_sha) as digest:
                        r=get(v2,strategy='window-reference')
                        self.assertTrue(r['decision']['existing_target_scan_skipped'])
                        self.assertEqual(r['decision']['segments']['fallback_windows'],1)
                        self.assertEqual(out.read_bytes(),n)
                        self.assertFalse(any(Path(c.args[0])==out for c in digest.call_args_list))
                        self.assertTrue(any(Path(c.args[0]).name.startswith('.arf-part-') for c in digest.call_args_list))
                    # Same version retry MUST verify the installed bytes, not trust state.
                    with patch('fusion_release.client.file_sha',wraps=file_sha) as digest:
                        r=get(v2,strategy='window-reference')
                        self.assertEqual(r['layout'],'existing')
                        self.assertTrue(any(Path(c.args[0])==out for c in digest.call_args_list))
                    with out.open('r+b') as f:f.write(b'bad!')
                    r=get(v2,strategy='window-reference');self.assertEqual(out.read_bytes(),n)
                    self.assertFalse(r['decision']['existing_target_scan_skipped'])
                finally:server.shutdown();thread.join(5)
