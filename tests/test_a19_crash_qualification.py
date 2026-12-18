"""Process-death qualification for SQLite security journal transactions."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from fusion_release.security_state import SecurityState, read_export

CHILD = """
import os, sys
from fusion_release.security_state import SecurityState
s = SecurityState(sys.argv[1], capacity=8)
original = s._append
def crash(code, generation):
    if sys.argv[2] == 'before_append':
        os._exit(73)
    original(code, generation)
    os._exit(73)
if sys.argv[2] != 'after_commit':
    s._append = crash
s.accept_policy(2, 'b'*64)
os._exit(73)
"""

class CrashQualification(unittest.TestCase):
    def test_policy_transaction_process_death(self):
        for boundary in ('before_append', 'after_append', 'after_commit'):
            with self.subTest(boundary=boundary), tempfile.TemporaryDirectory() as d:
                path = Path(d) / 'security.db'
                state = SecurityState(path, capacity=8)
                state.accept_policy(1, 'a'*64)
                state.close()
                before = read_export(path)
                result = subprocess.run([sys.executable, '-c', CHILD, str(path), boundary],
                                        timeout=30, capture_output=True)
                self.assertEqual(result.returncode, 73, result.stderr)
                recovered = read_export(path)
                if boundary != 'after_commit':
                    self.assertEqual(recovered, before)
                else:
                    self.assertEqual(recovered['policy'], dict(generation=2, fingerprint='b'*64))
                    self.assertEqual(recovered['journal']['head']['sequence'], 2)
                state = SecurityState(path, capacity=8)
                try:
                    state.accept_policy(2, 'b'*64)
                    with self.assertRaises(ValueError):
                        state.accept_policy(1, 'a'*64)
                    self.assertEqual(state.snapshot()['head']['sequence'], 2)
                finally:
                    state.close()

if __name__ == '__main__':
    unittest.main()
