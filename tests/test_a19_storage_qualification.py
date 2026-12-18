"""a19: real SQLite page quota exhaustion and concurrent journal writes."""
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from fusion_release.security_state import SecurityState, read_export, verify_snapshot

class StorageQualification(unittest.TestCase):
    def test_sqlite_full_rolls_back_policy_and_journal(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'state.db'
            s = SecurityState(path, capacity=2048)
            try:
                s.accept_policy(1, 'a'*64)
                before = read_export(path)
                # Force actual SQLITE_FULL using a page quota and a large
                # transactional allocation at the journal append boundary.
                pages = s.db.execute('PRAGMA page_count').fetchone()[0]
                s.db.execute('PRAGMA max_page_count=%d' % pages)
                original = s._append
                def exhausted(code, generation):
                    original(code, generation)
                    s.db.execute('CREATE TABLE quota_probe (payload BLOB)')
                    s.db.execute('INSERT INTO quota_probe VALUES (zeroblob(4194304))')
                s._append = exhausted
                with self.assertRaises(sqlite3.OperationalError) as caught:
                    s.accept_policy(2, 'b'*64)
                self.assertEqual(caught.exception.sqlite_errorcode, sqlite3.SQLITE_FULL)
                self.assertEqual(read_export(path), before)
                s._append = original
                s.db.execute('PRAGMA max_page_count=1073741823')
                s.accept_policy(2, 'b'*64)
                self.assertEqual(s.snapshot()['head']['sequence'], 2)
            finally:
                s.close()
            self.assertEqual(read_export(path)['policy'], dict(generation=2, fingerprint='b'*64))

    def test_concurrent_independent_connections_preserve_chain(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'state.db'
            s = SecurityState(path, capacity=128)
            s.accept_policy(1, 'a'*64)
            s.close()
            def writer(_):
                state = SecurityState(path, capacity=128)
                try:
                    for i in range(32):
                        self.assertTrue(state.record('AUTH_DENIED'))
                finally:
                    state.close()
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(writer, range(4)))
            snapshot = read_export(path)['journal']
            self.assertTrue(verify_snapshot(snapshot))
            self.assertEqual(snapshot['head']['sequence'], 129)
            self.assertEqual(len(snapshot['events']), 128)
            self.assertEqual(snapshot['events'][0]['event']['sequence'], 2)

if __name__ == '__main__':
    unittest.main()
