"""Differential tests: streaming admission must match the full export oracle.

The oracle intentionally retains the independent JSON parse/canonicalization
and full snapshot verifier. Rehashing modified unanchored tail records avoids
trivial digest failures, so the canonical-format and shape checks are tested.
"""
import random
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fusion_release import security_state as state
from fusion_release.metadata import canonical, digest
from fusion_release.witness import check_lineage, issue_approval, verify_approval


class StreamingWitnessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'state.sqlite'
        self.s = state.SecurityState(self.path, 8)
        self.s.accept_policy(1, 'a' * 64)
        self.initial = state.read_export(self.path)
        key = Ed25519PrivateKey.generate()
        approval = issue_approval(self.initial, self.initial['policy'], key, 'lab')
        body = verify_approval(approval, key.public_key(), 'lab')
        self.s.close()
        self.s = state.SecurityState(self.path, 8, witness=body)
        self.addCleanup(self.s.close)
        self.body = body
        self.s.record('AUTH_DENIED')
        self.event = state.read_export(self.path)['journal']['events'][-1]['event']
        self.raw = canonical(self.event)

    def install_tail(self, raw):
        dg = digest(raw)
        with sqlite3.connect(self.path) as db:
            db.execute('UPDATE security_events SET event=?,digest=? WHERE seq=2', (raw,dg))
            db.execute('UPDATE security_checkpoint SET head=?', (dg,))

    def verdicts(self):
        def verdict(f):
            try:
                f()
                return True
            except (ValueError, sqlite3.Error, TypeError, RecursionError):
                return False
        oracle = verdict(lambda: check_lineage(state.read_export(self.path), self.body))
        streaming = verdict(lambda: self.s.accept_policy(1, 'a' * 64))
        self.assertFalse(self.s.db.in_transaction)
        self.assertEqual(streaming, oracle, 'stream and full-export verifier disagreed')
        return streaming

    def test_seeded_rehashed_tail_bit_mutations_match_oracle(self):
        rng = random.Random(210001)
        accepted = denied = 0
        for _ in range(2000):
            raw = bytearray(self.raw)
            i = rng.randrange(len(raw))
            raw[i] ^= 1 << rng.randrange(8)
            self.install_tail(bytes(raw))
            if self.verdicts(): accepted += 1
            else: denied += 1
        # Some mutations of the unsigned tail are valid canonical timestamps;
        # the original witness design does not authenticate that tail.
        self.assertGreater(accepted, 0)
        self.assertGreater(denied, 0)
        self.assertEqual(accepted + denied, 2000)

    def test_canonical_valid_records_and_numeric_boundaries(self):
        for code in sorted(state.CODES):
            for timestamp in (0, 1, 2**63-1, 10**250):
                self.install_tail(canonical(dict(self.event, code=code,time_ns=timestamp)))
                self.assertTrue(self.verdicts(), (code,timestamp))

    def test_noncanonical_or_wrong_shape_records_denied_even_rehashed(self):
        raw=self.raw
        time=str(self.event['time_ns']).encode()
        forms=[
            raw+b'\n', b' '+raw, raw.replace(b'":',b'": ',1),
            raw.replace(b'"AUTH_DENIED"',b'"AUTH_\\u0044ENIED"'),
            raw.replace(b'"generation":1',b'"generation":1,"generation":1'),
            raw.replace(b'"generation":1',b'"generation":true'),
            raw.replace(b'"generation":1',b'"generation":1.0'),
            raw.replace(b'"generation":1',b'"generation":1e0'),
            raw.replace(b'"generation":1',b'"generation":01'),
            raw.replace(b'"generation":1',b'"generation":2'),
            raw.replace(b'"generation":1',b'"generation":0'),
            raw.replace(b'"sequence":2',b'"sequence":1'),
            raw.replace(b'"sequence":2',b'"sequence":3'),
            raw.replace(b'"sequence":2',b'"sequence":2.0'),
            raw.replace(b'"sequence":2',b'"sequence":"2"'),
            raw.replace(b'"time_ns":'+time,b'"time_ns":-0'),
            raw.replace(b'"time_ns":'+time,b'"time_ns":-1'),
            raw.replace(b'"previous":"'+self.event['previous'].encode(),b'"previous":"'+b'0'*64),
            raw.replace(b'"AUTH_DENIED"',b'"NOT_A_CODE"'),
            raw[:-1]+b',"extra":0}',
            raw.replace(b'"time_ns":'+time,b'"time_ns":'+b'9'*512),
            b'\xff'+raw, b'[]', b'null',
        ]
        for candidate in forms:
            with self.subTest(candidate=candidate[:100]):
                self.assertNotEqual(candidate, raw)
                self.install_tail(candidate)
                self.assertFalse(self.verdicts())

    def test_every_event_is_hashed_on_every_admission(self):
        for _ in range(5): self.assertTrue(self.s.record('PEER_DENIED'))
        count=len(state.read_export(self.path)['journal']['events'])
        for _ in range(3):
            with patch.object(state,'digest', wraps=state.digest) as hasher, \
                 patch.object(state.json,'loads', side_effect=AssertionError('unexpected decoder')):
                self.s.accept_policy(1,'a'*64)
                self.assertEqual(hasher.call_count,count)
        with sqlite3.connect(self.path) as db:
            db.execute('UPDATE security_events SET digest=? WHERE seq=1',('0'*64,))
        self.assertFalse(self.verdicts())

    def test_rehashed_fork_at_signed_anchor_is_denied(self):
        # The attacker can form a self-consistent new chain, but cannot
        # produce the original independently signed digest at sequence 1.
        first=dict(self.initial['journal']['events'][0]['event'])
        first['time_ns']+=1
        first_dg=digest(canonical(first))
        tail=dict(self.event,previous=first_dg)
        tail_dg=digest(canonical(tail))
        with sqlite3.connect(self.path) as db:
            db.execute('UPDATE security_events SET event=?,digest=? WHERE seq=1',
                       (canonical(first),first_dg))
            db.execute('UPDATE security_events SET event=?,digest=? WHERE seq=2',
                       (canonical(tail),tail_dg))
            db.execute('UPDATE security_checkpoint SET head=?',(tail_dg,))
        self.assertTrue(state.verify_snapshot(state.read_export(self.path)['journal']))
        self.assertFalse(self.verdicts())

    def test_streaming_verifier_cannot_be_used_outside_transaction(self):
        with self.assertRaisesRegex(ValueError,'requires a transaction'):
            state._verify_witnessed_db(self.s.db,8,self.body)

    def test_pruned_anchor_predecessor_and_exhausted_budget_match(self):
        while self.s.record('PEER_DENIED'):
            self.assertTrue(self.verdicts())
        snapshot=state.read_export(self.path)['journal']
        self.assertEqual(snapshot['events'][0]['event']['sequence'],2)
        self.assertEqual(check_lineage(state.read_export(self.path),self.body),0)
        self.assertTrue(self.verdicts())
        # Even a canonical and self-consistent newer journal is not valid
        # once it no longer contains the approved checkpoint/predecessor.
        unwitnessed=state.SecurityState(self.path,8)
        try:unwitnessed.record('AUTH_DENIED')
        finally:unwitnessed.close()
        self.assertFalse(self.verdicts())


if __name__ == '__main__':
    unittest.main()
