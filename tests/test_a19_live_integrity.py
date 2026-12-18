"""Adversarial regression: witnessed state must not accept tampering after open."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fusion_release.security_state import SecurityState, read_export
from fusion_release.witness import issue_approval, verify_approval

class LiveIntegrityQualification(unittest.TestCase):
    def test_corrupt_retained_event_detected_by_snapshot_and_reopen(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'state.db'
            s = SecurityState(path, 8)
            s.accept_policy(1, 'a'*64)
            key = Ed25519PrivateKey.generate()
            raw = issue_approval(read_export(path), dict(generation=1,
                fingerprint='a'*64), key, 'lab')
            body = verify_approval(raw, key.public_key(), 'lab')
            s.close()
            s = SecurityState(path, 8, witness=body)
            try:
                with sqlite3.connect(path) as db:
                    db.execute("UPDATE security_events SET digest=? WHERE seq=1", ('0'*64,))
                with self.assertRaises(ValueError):
                    s.snapshot()
                with self.assertRaises(ValueError):
                    s.accept_policy(1, 'a'*64)
                with self.assertRaises(ValueError):
                    s.record('AUTH_DENIED')
            finally:
                s.close()
            with self.assertRaises(ValueError):
                SecurityState(path, 8, witness=body)

if __name__ == '__main__':
    unittest.main()
