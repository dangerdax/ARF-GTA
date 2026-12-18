"""Additional pinned TLS peer-key identity check; normal PKI validation remains."""
import hashlib
import hmac
import datetime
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

def live_peer_pin(sock):
    """Use only a real TLS-authenticated certificate, not an HTTP header."""
    try:
        der=sock.getpeercert(binary_form=True)
        cert=x509.load_der_x509_certificate(der)
        now=datetime.datetime.now(datetime.timezone.utc)
        if not cert.not_valid_before_utc<=now<cert.not_valid_after_utc:
            raise PeerIdentityError('TLS client certificate outside validity interval')
        return spki_sha256(cert)
    except (ValueError,TypeError,AttributeError) as exc:
        if isinstance(exc,PeerIdentityError):raise
        raise PeerIdentityError('TLS client certificate unavailable') from exc
