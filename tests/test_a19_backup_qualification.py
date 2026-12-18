"""a19: backup recovery and corruption rejection against an external witness."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fusion_release.security_state import SecurityState, read_export
from fusion_release.witness import issue_approval, verify_approval, check_lineage

def backup(source, target):
    with sqlite3.connect(source) as src, sqlite3.connect(target) as dst:
        src.backup(dst)
    target.chmod(0o600)

class BackupQualification(unittest.TestCase):
    def test_recovery_requires_current_witness_lineage(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root/'live.db'
            stale = root/'stale.db'
            good = root/'good.db'
            corrupt = root/'corrupt.db'
            key = Ed25519PrivateKey.generate()
            p1 = dict(generation=1, fingerprint='a'*64)
            p2 = dict(generation=2, fingerprint='b'*64)
            s = SecurityState(path, 8)
            s.accept_policy(1, 'a'*64)
            old = issue_approval(read_export(path), p1, key, 'lab')
            backup(path, stale)
            s.record('AUTH_DENIED')
            raw = issue_approval(read_export(path), p2, key, 'lab', old)
            body = verify_approval(raw, key.public_key(), 'lab')
            s.close()
            s = SecurityState(path, 8, witness=body)
            s.accept_policy(2, 'b'*64)
            expected = read_export(path)
            backup(path, good)
            s.close()
            backup(good, corrupt)
            with sqlite3.connect(corrupt) as db:
                db.execute("UPDATE security_events SET digest=? WHERE seq=3", ('0'*64,))
            for candidate in (stale, corrupt):
                with self.subTest(candidate=candidate.name):
                    with self.assertRaises(ValueError):
                        SecurityState(candidate, 8, witness=body)
            broken = root/'broken.db'
            broken.write_bytes(b'not a sqlite database')
            broken.chmod(0o600)
            with self.assertRaises(sqlite3.DatabaseError):
                SecurityState(broken, 8, witness=body)
            restored = root/'restored.db'
            backup(good, restored)
            self.assertEqual(read_export(restored), expected)
            self.assertEqual(check_lineage(read_export(restored), body), 7)
            s = SecurityState(restored, 8, witness=body)
            try:
                with self.assertRaises(ValueError):
                    s.accept_policy(1, 'a'*64)
                s.accept_policy(2, 'b'*64)
                self.assertTrue(s.record('AUTH_DENIED'))
            finally:
                s.close()
            self.assertEqual(read_export(restored)['journal']['head']['sequence'], 4)

if __name__ == '__main__':
    unittest.main()
