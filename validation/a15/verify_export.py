"""Recheck exported signed test receipts without private keys.

Use the recorded challenge issuance time only to inspect historical signature
validity; this is not present-time acceptance or independent proof of receipt.
"""
import json
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fusion_release.metadata import canonical,digest
from fusion_release.receipts import verify_receipt
p=Path(__file__).with_name('measured-receipts.json');d=json.loads(p.read_text())
seen=set()
for c in d['cases']:
    receiver=Ed25519PublicKey.from_public_bytes(bytes.fromhex(c['receiver_public']))
    verifier=Ed25519PublicKey.from_public_bytes(bytes.fromhex(c['verifier_public']))
    for row in c['rows']:
        if not row['enabled']:continue
        raw=canonical(row['receipt']);b=verify_receipt(raw,receiver,verifier,now=row['receipt']['signed']['challenge']['issued'])
        assert digest(raw)==row['receipt_sha256']
        assert b['http_body_bytes']==row['http_body_bytes'] and b['observed']==row['layout'] and b['requests']==row['requests']
        nonce=b['challenge']['nonce'];assert nonce not in seen;seen.add(nonce)
assert len(seen)==d['summary']['receipts']
print('PASS historical verifier and receiver signatures, distinct challenges and recorded counters:',len(seen))
