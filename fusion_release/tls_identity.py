"""Additional pinned TLS peer-key identity check; normal PKI validation remains."""
import hashlib
import hmac
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from .metadata import hex32,IntegrityError

class PeerIdentityError(IntegrityError):
    """Unexpected peer key or unavailable peer identity; no HTTP request sent."""

def spki_sha256(cert):
    return hashlib.sha256(cert.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()

def certificate_pin(pem):
    """Compute from a certificate supplied via an independently trusted channel."""
    return spki_sha256(x509.load_pem_x509_certificate(pem))

def verify_peer(sock,expected):
    if not hex32(expected):raise IntegrityError('invalid TLS peer key pin')
    try:
        der=sock.getpeercert(binary_form=True)
        actual=spki_sha256(x509.load_der_x509_certificate(der))
    except (ValueError,TypeError,AttributeError) as exc:raise PeerIdentityError('TLS peer identity unavailable') from exc
    if not hmac.compare_digest(expected,actual):raise PeerIdentityError('TLS peer key mismatch')
