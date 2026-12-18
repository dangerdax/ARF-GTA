"""a19: witnessed rotation under abrupt process death."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fusion_release.security_state import SecurityState, read_export
from fusion_release.witness import issue_approval, verify_approval, check_lineage

CHILD = """
import os, sys
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fusion_release.security_state import SecurityState
from fusion_release.witness import verify_approval
body = verify_approval(Path(sys.argv[2]).read_bytes(),
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(sys.argv[3])), 'lab')
s = SecurityState(sys.argv[1], 8, witness=body)
original = s._append
def crash(code, generation):
    original(code, generation)
    os._exit(74)
if sys.argv[4] == 'uncommitted':
    s._append = crash
s.accept_policy(2, 'b'*64)
os._exit(74)
"""

class WitnessCrashQualification(unittest.TestCase):
    def test_signed_rotation_recovery(self):
        from cryptography.hazmat.primitives import serialization
        for boundary in ('uncommitted', 'committed'):
            with self.subTest(boundary=boundary), tempfile.TemporaryDirectory() as d:
                path = Path(d)/'state.db'
                approval = Path(d)/'approval'
                key = Ed25519PrivateKey.generate()
                public = key.public_key()
                p1 = dict(generation=1, fingerprint='a'*64)
                p2 = dict(generation=2, fingerprint='b'*64)
                s = SecurityState(path, 8)
                s.accept_policy(1, 'a'*64)
                s.close()
                before = read_export(path)
                old = issue_approval(before, p1, key, 'lab')
                raw = issue_approval(before, p2, key, 'lab', old)
                approval.write_bytes(raw)
                body = verify_approval(raw, public, 'lab')
                pubhex = public.public_bytes(serialization.Encoding.Raw,
                    serialization.PublicFormat.Raw).hex()
                result = subprocess.run([sys.executable, '-c', CHILD, str(path),
                    str(approval), pubhex, boundary], timeout=30, capture_output=True)
                self.assertEqual(result.returncode, 74, result.stderr)
                recovered = read_export(path)
                self.assertEqual(recovered['policy'], p1 if boundary == 'uncommitted' else p2)
                self.assertEqual(check_lineage(recovered, body), 8 if boundary == 'uncommitted' else 7)
                s = SecurityState(path, 8, witness=body)
                try:
                    with self.assertRaises(ValueError):
                        s.accept_policy(1, 'a'*64)
                    with self.assertRaises(ValueError):
                        s.accept_policy(2, 'c'*64)
                    s.accept_policy(2, 'b'*64)
                    self.assertEqual(s.snapshot()['head']['sequence'], 2)
                finally:
                    s.close()
                self.assertEqual(read_export(path)['policy'], p2)
                self.assertEqual(check_lineage(read_export(path), body), 7)
                with self.assertRaises(ValueError):
                    SecurityState(path, 8, witness=verify_approval(old, public, 'lab'))

if __name__ == '__main__':
    unittest.main()
