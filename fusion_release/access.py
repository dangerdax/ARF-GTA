"""Operator-owned, deny-by-default access grants for controlled deployments.

Credentials are random 256-bit bearer tokens; only SHA-256 digests are stored.
Grants are explicitly restricted to immutable release IDs, not inferred from
publisher-provided metadata. Config replacement is atomic and live. Previously
started responses are not retroactively revoked. Use separate state directories
and OS users if clients are mutually untrusted.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import stat
import threading
import time
from pathlib import Path
from .metadata import PROJECT,hex32,_unique,canonical

MAX_ACL=1024*1024
MAX_CLIENTS=256
MAX_RELEASES=512

class AccessDenied(Exception):
    def __init__(self,status,code=None):
        self.status=status;self.code=code or {401:'AUTH_DENIED',404:'SCOPE_DENIED',429:'RATE_LIMITED',503:'ACL_UNAVAILABLE'}.get(status,'REQUEST_REJECTED')
        super().__init__('access denied')

def token_digest(token):
    # Exactly 256 random bits represented as lowercase hex, not a password.
    if not hex32(token):raise ValueError('token must be generated 64-character lowercase hex')
    return hashlib.sha256(token.encode('ascii')).hexdigest()

def new_token(): return secrets.token_hex(32)

@dataclass(frozen=True)
class Grant:
    identity:str
    releases:frozenset
    expires:int
    concurrency:int
    requests_per_minute:int
    spki_pins:frozenset=frozenset()

def parse_acl(raw,require_mtls=False):
    if not 0<len(raw)<=MAX_ACL:raise ValueError('access configuration bound')
    doc=json.loads(raw,object_pairs_hook=_unique)
    if type(doc) is not dict or set(doc)!={'schema','generation','clients'} or doc['schema']!=('arf-acl/2' if require_mtls else 'arf-acl/1'):
        raise ValueError('invalid access configuration')
    gen=doc['generation'];rows=doc['clients']
    if type(gen) is not int or not 1<=gen<=2**63-1 or type(rows) is not list or len(rows)>MAX_CLIENTS:
        raise ValueError('access configuration bound')
    result={};identities=set();all_pins=set()
    for row in rows:
        fields={'id','token_sha256','release_ids','expires','concurrency','requests_per_minute'}
        if require_mtls:fields.add('client_spki_sha256')
        if type(row) is not dict or set(row)!=fields:
            raise ValueError('invalid grant')
        ident=row['id'];dg=row['token_sha256'];releases=row['release_ids'];expires=row['expires']
        conc=row['concurrency'];rpm=row['requests_per_minute']
        if not isinstance(ident,str) or not PROJECT.fullmatch(ident) or ident in identities or not hex32(dg) or dg in result:
            raise ValueError('duplicate or invalid principal')
        if type(releases) is not list or len(releases)>MAX_RELEASES or not all(hex32(x) for x in releases) or len(set(releases))!=len(releases):
            raise ValueError('invalid release allowlist')
        if type(expires) is not int or not 0<expires<=2**63-1 or type(conc) is not int or not 1<=conc<=16 or type(rpm) is not int or not 1<=rpm<=60000:
            raise ValueError('invalid grant limits')
        pins=row.get('client_spki_sha256',[])
        if require_mtls:
            if type(pins) is not list or not 1<=len(pins)<=4 or not all(hex32(x) for x in pins) or len(set(pins))!=len(pins) or any(x in all_pins for x in pins):raise ValueError('invalid or shared client peer pins')
            all_pins.update(pins)
        result[dg]=Grant(ident,frozenset(releases),expires,conc,rpm,frozenset(pins));identities.add(ident)
    return gen,hashlib.sha256(canonical(doc)).hexdigest(),result

class AccessPolicy:
    def __init__(self,path,*,require_mtls=False,security_state=None):
        if type(require_mtls) is not bool or require_mtls!=(security_state is not None):raise ValueError('hardened ACL requires durable security state')
        self.require_mtls=require_mtls;self.security_state=security_state
        self.path=Path(path);self.lock=threading.Lock();self.generation=0;self.fingerprint=None;self.counters={}
        with self.lock:self._load()
    def _load(self,*,with_budget=False):
        # The config directory is trusted. Read a single inode, never a symlink.
        fd=os.open(self.path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0))
        with os.fdopen(fd,'rb') as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_mode&0o022 or st.st_size>MAX_ACL:
                raise ValueError('unsafe access configuration file')
            raw=f.read(MAX_ACL+1)
        generation,fp,grants=parse_acl(raw,self.require_mtls)
        if generation<self.generation or (generation==self.generation and fp!=self.fingerprint):
            raise ValueError('access configuration rollback or conflict')
        remaining=self.security_state.accept_policy(generation,fp) if self.security_state is not None else None
        self.generation=generation;self.fingerprint=fp
        active={g.identity for g in grants.values()}
        self.counters={k:v for k,v in self.counters.items() if k in active or v[0]>0}
        return (grants,remaining) if with_budget else grants
    def check(self):
        with self.lock:return self._load(with_budget=True)[1]
    @contextmanager
    def admit(self,auth,release_id,peer_pin=None):
        if not isinstance(auth,str) or not auth.startswith('Bearer '):raise AccessDenied(401)
        try:dg=token_digest(auth[7:])
        except ValueError:raise AccessDenied(401) from None
        with self.lock:
            try:grants=self._load()
            except (OSError,ValueError,TypeError,RecursionError,sqlite3.Error):raise AccessDenied(503) from None
            # Uniform digest check over bounded grants. Do not return secret values.
            grant=None
            for stored,g in grants.items():
                if hmac.compare_digest(stored,dg):grant=g
            if grant is None or time.time()>=grant.expires:raise AccessDenied(401)
            if self.require_mtls and (not hex32(peer_pin) or not any(hmac.compare_digest(peer_pin,p) for p in grant.spki_pins)):raise AccessDenied(401,'PEER_DENIED')
            if release_id not in grant.releases:raise AccessDenied(404)
            now=time.monotonic()
            active,tokens,last=self.counters.get(grant.identity,(0,float(grant.requests_per_minute),now))
            tokens=min(float(grant.requests_per_minute),tokens+max(0,now-last)*grant.requests_per_minute/60)
            if active>=grant.concurrency or tokens<1:raise AccessDenied(429)
            self.counters[grant.identity]=(active+1,tokens-1,now)
        try:yield grant
        finally:
            with self.lock:
                active,tokens,last=self.counters[grant.identity]
                self.counters[grant.identity]=(active-1,tokens,last)
