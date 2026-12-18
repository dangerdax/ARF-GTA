"""Corrupt journal rows must fail before unbounded Python parsing."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from fusion_release import security_state as state
from fusion_release.metadata import canonical, digest
from fusion_release.witness import issue_approval, verify_approval


class JournalReadBounds(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'state.sqlite'
        self.s = state.SecurityState(self.path, 8)
        self.addCleanup(self.s.close)
        self.s.accept_policy(1, 'a' * 64)
        self.before = state.read_export(self.path)
        key = Ed25519PrivateKey.generate()
        approval = issue_approval(self.before, self.before['policy'], key, 'lab')
        self.s.witness = verify_approval(approval, key.public_key(), 'lab')

    def execute(self, sql, params=()):
        with sqlite3.connect(self.path) as db:
            db.execute(sql, params)

    def test_oversized_event_is_rejected_before_json_parse(self):
        for size in (state.MAX_EVENT_BYTES + 1, 2 * 1024 * 1024):
            with self.subTest(size=size):
                self.execute('UPDATE security_events SET event=zeroblob(?)', (size,))
                with patch.object(state.json, 'loads', wraps=state.json.loads) as parse:
                    with self.assertRaises(ValueError):
                        self.s.accept_policy(1, 'a' * 64)
                    with self.assertRaises(ValueError):
                        self.s.record('AUTH_DENIED')
                    with self.assertRaises(ValueError):
                        state.read_export(self.path)
                    parse.assert_not_called()
                self.assertFalse(self.s.db.in_transaction)
                row = self.before['journal']['events'][0]
                self.execute('UPDATE security_events SET event=?', (canonical(row['event']),))
                self.assertEqual(state.read_export(self.path), self.before)

    def test_extra_records_rejected_after_at_most_expected_parses(self):
        with sqlite3.connect(self.path) as db:
            db.executemany('INSERT INTO security_events VALUES (?,?,?)',
                           ((n, b'not json', 'a' * 64) for n in range(2, 10002)))
        with patch.object(state.json, 'loads', wraps=state.json.loads) as parse:
            with self.assertRaisesRegex(ValueError, 'retention count'):
                self.s.snapshot()
            self.assertEqual(parse.call_count, 1)
        self.assertFalse(self.s.db.in_transaction)

    def test_capacity_mismatch_rejected_before_event_parsing(self):
        self.execute('UPDATE security_checkpoint SET capacity=65536')
        with patch.object(state.json, 'loads', wraps=state.json.loads) as parse:
            with self.assertRaisesRegex(ValueError, 'capacity change'):
                self.s.accept_policy(1, 'a' * 64)
            parse.assert_not_called()

    def test_invalid_checkpoint_bounds_rejected_before_event_parsing(self):
        for sql in ('UPDATE security_checkpoint SET capacity=65537',
                    'UPDATE security_checkpoint SET seq=-1',
                    'UPDATE security_checkpoint SET head=zeroblob(2097152)'):
            with self.subTest(sql=sql):
                self.execute(sql)
                with patch.object(state.json, 'loads', wraps=state.json.loads) as parse:
                    with self.assertRaises(ValueError):
                        state.read_export(self.path)
                    parse.assert_not_called()
                head = self.before['journal']['head']
                self.execute('UPDATE security_checkpoint SET capacity=8,seq=?,head=?',
                             (head['sequence'], head['digest']))

    def test_sqlite_limit_restored_on_success_and_failure(self):
        original = self.s.db.getlimit(sqlite3.SQLITE_LIMIT_LENGTH)
        self.s.snapshot()
        self.assertEqual(self.s.db.getlimit(sqlite3.SQLITE_LIMIT_LENGTH), original)
        self.execute('UPDATE security_events SET event=zeroblob(2097152)')
        with self.assertRaises(ValueError):
            self.s.snapshot()
        self.assertEqual(self.s.db.getlimit(sqlite3.SQLITE_LIMIT_LENGTH), original)

    def test_max_width_valid_event_still_reads(self):
        event = dict(sequence=1, time_ns=2**63-1, generation=2**63-1,
                     code='TLS_HANDSHAKE_FAILED', previous=state.ZERO)
        raw = canonical(event)
        self.assertLess(len(raw), state.MAX_EVENT_BYTES)
        dg = digest(raw)
        with sqlite3.connect(self.path) as db:
            db.execute('UPDATE security_checkpoint SET generation=?,head=?',
                       (event['generation'], dg))
            db.execute('UPDATE security_events SET event=?,digest=?', (raw, dg))
        self.assertEqual(state.read_export(self.path)['journal']['events'],
                         [dict(event=event, digest=dg)])

    def test_empty_journal_and_exact_retention_remain_valid(self):
        other = state.SecurityState(Path(self.path.parent) / 'empty.sqlite', 2)
        try:
            self.assertEqual(other.snapshot()['events'], [])
            other.accept_policy(1, 'b' * 64)
            other.record('AUTH_DENIED')
            other.record('PEER_DENIED')
            snap = other.snapshot()
            self.assertEqual([e['event']['sequence'] for e in snap['events']], [2, 3])
            self.assertTrue(state.verify_snapshot(snap))
        finally:
            other.close()


if __name__ == '__main__':
    unittest.main()
