"""Receiver-signed, challenge-bound delivery claims; advisory evidence only.

The verifier must pin a receiver key independently and keep its SQLite state
trusted. A receiver controls its own timing; a valid signature is not remote
attestation or independent proof of physical transfer.
"""
import json
import os
import stat
import secrets
import sqlite3
import time
from urllib.parse import urlsplit
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from .metadata import canonical,digest,hex32,PROJECT,_unique,IntegrityError,key_id
from .profile import scope
from .policy import STRATEGIES,validate_hints
from .digital_twin import STAGES,MAX_NS,DigitalTwin
from .chunks import MAX_ARTIFACT
from math import isfinite

DOMAIN=b'ARF-RECEIVER-RECEIPT/1\x00'
CHALLENGE_DOMAIN=b'ARF-VERIFIER-CHALLENGE/1\x00'
MAX_RECEIPT=32*1024
MAX_TTL=86400
ROUTES=set(STRATEGIES)-{'auto'}
OBSERVED=ROUTES|{'existing','whole-cold','whole-fallback'}
PIN_FIELDS={'audience','receiver','origin_scope','release_id','artifact_sha256','project','version',
            'artifact_bytes','release_signer','policy_generation','policy_fingerprint','requested_strategy','tls_spki_sha256'}
CHALLENGE_FIELDS=PIN_FIELDS|{'schema','nonce','issued','expires','verifier','challenge_signature'}
BODY_FIELDS={'schema','challenge','status','requested','observed','http_body_bytes','requests',
             'reused_bytes','downloaded_bytes','retry_failures','features','timing'}

def _int(v,lo,hi):return type(v) is int and lo<=v<=hi
def _reject(msg):raise IntegrityError(msg)
def _now(now=None):
    now=int(time.time()) if now is None else now
    if not _int(now,0,2**63-1-MAX_TTL):_reject('invalid verifier clock')
    return now

def pins(origin,trust,release_public,receiver_public,audience,release_id,pin,project,version,size,tls_spki_sha256,requested='auto'):
    """Create expected pins from independently trusted publication inputs."""
    u=urlsplit(origin)
    if u.scheme!='https' or not u.hostname or u.username or u.password or u.path not in ('','/') or u.query or u.fragment:
        _reject('invalid receipt origin')
    if trust is None or not trust.authority.endswith(':'+project):_reject('root-authorized receipt required')
    trust.authorize(release_public)
    receiver=key_id(receiver_public)
    if receiver in (key_id(release_public),trust.authority.split(':')[1]):_reject('separate receiver signing key required')
    result=dict(audience=audience,receiver=receiver,origin_scope=scope(u.hostname,u.port or 443,trust.authority),
        release_id=release_id,artifact_sha256=pin,project=project,version=version,artifact_bytes=size,
        release_signer=key_id(release_public),policy_generation=trust.generation,policy_fingerprint=trust.fingerprint,requested_strategy=requested,tls_spki_sha256=tls_spki_sha256)
    _validate_pins(result)
    return result

def _validate_pins(p):
    if type(p) is not dict or set(p)!=PIN_FIELDS:_reject('receipt pins schema')
    if any(not hex32(p[k]) for k in ('audience','receiver','origin_scope','release_id','artifact_sha256','release_signer','policy_fingerprint','tls_spki_sha256')):_reject('receipt pins')
    if p['requested_strategy'] not in STRATEGIES:_reject('receipt requested strategy')
    if p['receiver']==p['release_signer']:_reject('receiver and publisher key must differ')
    if not isinstance(p['project'],str) or not PROJECT.fullmatch(p['project']):_reject('receipt project')
    if not _int(p['version'],1,2**63-1) or not _int(p['policy_generation'],1,2**63-1) or not _int(p['artifact_bytes'],1,MAX_ARTIFACT):_reject('receipt bounds')

def _challenge(c,now,verifier_public=None):
    if type(c) is not dict or set(c)!=CHALLENGE_FIELDS or c['schema']!='arf-receipt-challenge/1' or not hex32(c['nonce']):_reject('receipt challenge schema')
    _validate_pins({k:c[k] for k in PIN_FIELDS})
    if not hex32(c['verifier']) or c['verifier'] in (c['receiver'],c['release_signer']) or not isinstance(c['challenge_signature'],str) or len(c['challenge_signature'])!=128:_reject('receipt verifier identity')
    if verifier_public is not None:
        if not isinstance(verifier_public,Ed25519PublicKey) or key_id(verifier_public)!=c['verifier']:_reject('receipt verifier key pin')
        try:verifier_public.verify(bytes.fromhex(c['challenge_signature']),CHALLENGE_DOMAIN+canonical({k:v for k,v in c.items() if k!='challenge_signature'}))
        except (InvalidSignature,ValueError,TypeError) as exc:raise IntegrityError('invalid verifier challenge signature') from exc
    if not _int(c['issued'],0,2**63-1) or not _int(c['expires'],0,2**63-1) or not c['issued']<=now<c['expires'] or not 1<=c['expires']-c['issued']<=MAX_TTL:_reject('receipt challenge expired or invalid')
    return c

def prepare(challenge,private,verifier_public,origin,trust,release_public,release_id,pin,project,version,requested):
    """Validate before download. Artifact size checked against signed manifest."""
    if not isinstance(private,Ed25519PrivateKey):_reject('Ed25519 receiver private key required')
    if not isinstance(verifier_public,Ed25519PublicKey):_reject('pinned verifier key required')
    c=_challenge(challenge,_now(),verifier_public)
    expected=pins(origin,trust,release_public,private.public_key(),c['audience'],release_id,pin,project,version,c['artifact_bytes'],c['tls_spki_sha256'],requested)
    if c['verifier']==trust.authority.split(':')[1]:_reject('separate verifier signing key required')
    if any(c[k]!=v for k,v in expected.items()):_reject('receipt challenge pin mismatch')
    # Freeze caller-owned mutable object before performing any I/O.
    return json.loads(canonical(c))

def _features(f,size):
    if type(f) is not dict or set(f)!={'schema','params','artifact_bytes','authorized','candidates'} or f['schema']!='arf-route-features/1' or f['artifact_bytes']!=size or type(f['artifact_bytes']) is not int:_reject('receipt route features')
    p=f['params']
    if type(p) is not list or len(p)!=4 or any(type(x) not in (int,float) or not isfinite(x) for x in p):_reject('receipt rate inputs')
    validate_hints(*p[:2])
    if any(not 1<=x<=1e15 for x in p[2:]):_reject('receipt service rates')
    candidates=f['candidates']
    if type(candidates) is not list or not 1<=len(candidates)<=32:_reject('receipt candidate bound')
    seen=set()
    for c in candidates:
        if type(c) is not dict or set(c)!={'name','wire','requests','raw_network','compressed','base_scan'} or not isinstance(c['name'],str) or c['name'] not in ROUTES or c['name'] in seen:_reject('receipt candidate identity')
        if any(not _int(c[k],0,2**50) for k in ('wire','requests','raw_network','compressed','base_scan')):_reject('receipt candidate metrics')
        seen.add(c['name'])
    if f['authorized'] not in seen:_reject('receipt authorized route missing')

def _timing(t,observed):
    if type(t) is not dict or set(t)!={'schema','stages_ns','total_ns','observed','learning_eligible'} or t['schema']!='arf-route-timing/1' or t['observed']!=observed or type(t['learning_eligible']) is not bool:_reject('receipt timing identity')
    s=t['stages_ns']
    if type(s) is not dict or set(s)!=set(STAGES) or any(not _int(v,0,MAX_NS) for v in s.values()) or not _int(t['total_ns'],1,MAX_NS) or t['total_ns']!=sum(s.values()):_reject('receipt timing bounds')

def _body(b,now):
    if type(b) is not dict or set(b)!=BODY_FIELDS or b['schema']!='arf-receiver-receipt/1':_reject('receipt body schema')
    c=_challenge(b['challenge'],now);size=c['artifact_bytes']
    if b['requested']!=c['requested_strategy'] or b['observed'] not in OBSERVED or b['status'] not in ('installed','existing-verified'):_reject('receipt route status')
    if not _int(b['http_body_bytes'],0,2**60) or not _int(b['requests'],1,2**40) or not _int(b['retry_failures'],0,b['requests']):_reject('receipt transfer counters')
    if not _int(b['reused_bytes'],0,size) or not _int(b['downloaded_bytes'],0,size) or b['reused_bytes']+b['downloaded_bytes']!=size:_reject('receipt reconstruction counters')
    f,t=b['features'],b['timing']
    if (b['status']=='existing-verified')!=(b['observed']=='existing'):_reject('receipt existing status mismatch')
    if b['observed']=='existing':
        if f is not None or t is not None or b['downloaded_bytes']!=0:_reject('existing artifact is not transfer training')
    else:
        if f is not None:_features(f,size)
        if t is not None:_timing(t,b['observed'])
        if t is not None and t['learning_eligible'] and (f is None or f['authorized']!=b['observed'] or b['retry_failures'] or b['observed'] not in ROUTES):_reject('receipt ineligible training')
    return b

def complete(challenge,private,result,requested,retry_failures):
    """Called after manifest/digest acceptance and durable install/confirmation."""
    if challenge['artifact_bytes']!=result['artifact_bytes']:_reject('receipt artifact size mismatch')
    d=result.get('decision',{})
    b=dict(schema='arf-receiver-receipt/1',challenge=challenge,status='existing-verified' if result['layout']=='existing' else 'installed',
        requested=requested,observed=result['layout'],http_body_bytes=result['http_body_bytes'],requests=result['requests'],
        reused_bytes=result['reused_bytes'],downloaded_bytes=result['downloaded_bytes'],retry_failures=retry_failures,
        features=d.get('route_features'),timing=d.get('route_timing'))
    _body(b,_now())
    e={'signed':b,'signature':private.sign(DOMAIN+canonical(b)).hex()}
    if len(canonical(e))>MAX_RECEIPT:_reject('receipt size')
    return e

def verify_receipt(raw,public,verifier_public,now=None):
    """Authenticates format/signature/time only; ledger acceptance is separate."""
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_RECEIPT or not isinstance(public,Ed25519PublicKey) or not isinstance(verifier_public,Ed25519PublicKey):_reject('receipt envelope bound')
    try:
        e=json.loads(raw,object_pairs_hook=_unique)
        if type(e) is not dict or set(e)!={'signed','signature'} or type(e['signature']) is not str or len(e['signature'])!=128 or canonical(e)!=raw:_reject('receipt noncanonical envelope')
        b=_body(e['signed'],_now(now))
        _challenge(b['challenge'],_now(now),verifier_public)
        if b['challenge']['receiver']!=key_id(public):_reject('receipt receiver pin')
        public.verify(bytes.fromhex(e['signature']),DOMAIN+canonical(b))
        return b
    except (InvalidSignature,KeyError,TypeError,ValueError,OverflowError,RecursionError) as exc:
        if isinstance(exc,IntegrityError):raise
        raise IntegrityError('invalid signed receipt') from exc

class ReceiptLedger:
    """Trusted local SQLite one-use verifier. Bounded live records, fail closed."""
    def __init__(self,path,verifier_public,capacity=4096):
        if not _int(capacity,1,65536):raise ValueError('receipt ledger capacity')
        if not isinstance(verifier_public,Ed25519PublicKey):_reject('pinned verifier key required')
        self.capacity=capacity;self.verifier_public=verifier_public
        fd=os.open(path,os.O_RDWR|os.O_CREAT|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0),0o600)
        try:
            st=os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_mode&0o077:_reject('receipt ledger must be owner-only regular file')
        finally:os.close(fd)
        self.db=sqlite3.connect(path,timeout=15)
        try:
            self.db.execute('PRAGMA journal_mode=WAL')
            self.db.execute('PRAGMA synchronous=FULL')
            with self.db:
                self.db.execute('CREATE TABLE IF NOT EXISTS receipt_verifier (id INTEGER PRIMARY KEY CHECK(id=1), key_id TEXT NOT NULL)')
                self.db.execute('INSERT OR IGNORE INTO receipt_verifier VALUES (1,?)',(key_id(verifier_public),))
                if self.db.execute('SELECT key_id FROM receipt_verifier WHERE id=1').fetchone()[0]!=key_id(verifier_public):
                    _reject('receipt ledger verifier mismatch')
                self.db.execute('CREATE TABLE IF NOT EXISTS receipt_clock (id INTEGER PRIMARY KEY CHECK(id=1), latest INTEGER NOT NULL)')
                self.db.execute('CREATE TABLE IF NOT EXISTS receipt_challenges (nonce TEXT PRIMARY KEY, expires INTEGER NOT NULL, challenge BLOB NOT NULL, accepted TEXT)')
        except BaseException:
            self.db.close();raise
    def close(self):self.db.close()
    def __enter__(self):return self
    def __exit__(self,*exc):self.close()
    def _advance(self,now):
        row=self.db.execute('SELECT latest FROM receipt_clock WHERE id=1').fetchone()
        if row and now<row[0]:_reject('receipt verifier clock rollback')
        self.db.execute('INSERT INTO receipt_clock VALUES (1,?) ON CONFLICT(id) DO UPDATE SET latest=excluded.latest',(now,))
        self.db.execute('DELETE FROM receipt_challenges WHERE expires<=?',(now,))
    def issue(self,expected,verifier_private,ttl=3600,now=None):
        _validate_pins(expected);now=_now(now)
        if not _int(ttl,1,MAX_TTL):raise ValueError('receipt challenge TTL')
        if not isinstance(verifier_private,Ed25519PrivateKey) or key_id(verifier_private.public_key())!=key_id(self.verifier_public):_reject('wrong verifier private key')
        verifier=key_id(self.verifier_public)
        if verifier in (expected['receiver'],expected['release_signer']):_reject('separate verifier signing key required')
        c=dict(expected,schema='arf-receipt-challenge/1',nonce=secrets.token_hex(32),issued=now,expires=now+ttl,verifier=verifier)
        c['challenge_signature']=verifier_private.sign(CHALLENGE_DOMAIN+canonical(c)).hex()
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');self._advance(now)
            if self.db.execute('SELECT COUNT(*) FROM receipt_challenges').fetchone()[0]>=self.capacity:_reject('receipt ledger full; do not evict active challenges')
            self.db.execute('INSERT INTO receipt_challenges VALUES (?,?,?,NULL)',(c['nonce'],c['expires'],canonical(c)))
        return c
    def accept(self,raw,public,now=None):
        now=_now(now);b=verify_receipt(raw,public,self.verifier_public,now);c=b['challenge'];ident=digest(raw)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');self._advance(now)
            row=self.db.execute('SELECT challenge,accepted FROM receipt_challenges WHERE nonce=?',(c['nonce'],)).fetchone()
            if row is None or row[0]!=canonical(c):_reject('unknown or mismatched receipt challenge')
            if row[1] is not None:_reject('receipt replay')
            self.db.execute('UPDATE receipt_challenges SET accepted=? WHERE nonce=?',(ident,c['nonce']))
        return b

class ReceiptLearner:
    """At-most-once retrospective ingestion. No recommendation is authorized."""
    def __init__(self,ledger,max_entries=128):
        self.ledger=ledger;self.twin=DigitalTwin(max_entries)
    def ingest(self,raw,public,now=None):
        from .policy import Candidate
        b=self.ledger.accept(raw,public,now)
        t,f=b['timing'],b['features']
        if t is None or f is None or not t['learning_eligible']:return False
        c=b['challenge']
        # Scope by origin/root/project, policy generation, receiver and audience.
        ctx=digest(canonical([c[k] for k in ('origin_scope','policy_generation','policy_fingerprint','receiver','audience','verifier','tls_spki_sha256')]))
        options=[Candidate(x['name'],x['wire'],x['requests'],x['raw_network'],0,{},{},x['compressed'],x['base_scan']) for x in f['candidates']]
        actual=next(x for x in options if x.name==b['observed'])
        d=self.twin.plan(options,actual,c['artifact_bytes'],tuple(f['params']),ctx)
        # Only receipt's actual authorized executed route, never the shadow choice.
        return self.twin.observe(d,actual.name,t,verified=True,auto_plan=b['requested']=='auto')
