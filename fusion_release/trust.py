"""Explicit offline-root-signed release key allowlist (not a TUF implementation).

The operator delivers a policy and generation pin through an independent
trusted channel. A higher generation can remove a compromised release key.
Root key rotation/recovery, online freshness discovery, and thresholds are
not implemented. A trusted local state database protects observed generations.
"""
import json
import time
from dataclasses import dataclass
from cryptography.exceptions import InvalidSignature
from .metadata import canonical,digest,hex32,PROJECT,_unique,IntegrityError,key_id,sign

MAX_POLICY=256*1024
MAX_KEYS=64

@dataclass(frozen=True)
class Trust:
    authority:str
    generation:int
    fingerprint:str
    expires:int
    allowed:frozenset

    def authorize(self,public,now=None):
        now=int(time.time()) if now is None else now
        if now>=self.expires or key_id(public) not in self.allowed:
            raise IntegrityError('release signer revoked, unauthorized, or policy expired')

def _validate(m,root_id,project,generation,now):
    if type(m) is not dict or set(m)!={'schema','root_id','project','generation','created','expires','release_keys'}:
        raise IntegrityError('invalid trust policy fields')
    if m['schema']!='arf-trust/1' or m['root_id']!=root_id or root_id in m['release_keys']:
        raise IntegrityError('wrong root or root used as release signer')
    if m['project']!=project or not isinstance(project,str) or not PROJECT.fullmatch(project):
        raise IntegrityError('wrong trust project')
    if type(generation) is not int or type(m['generation']) is not int or generation!=m['generation'] or not 1<=generation<=2**63-1:
        raise IntegrityError('wrong trust generation pin')
    if type(m['created']) is not int or type(m['expires']) is not int or not m['created']<=now<m['expires'] or m['expires']-m['created']>30*86400:
        raise IntegrityError('trust policy expired, premature, or overlong')
    keys=m['release_keys']
    if type(keys) is not list or len(keys)>MAX_KEYS or not all(hex32(k) for k in keys) or len(set(keys))!=len(keys):
        raise IntegrityError('invalid authorized release keys')
    return frozenset(keys)

def issue(root_private,project,generation,release_keys,valid_days=7,now=None):
    if type(valid_days) is not int or not 1<=valid_days<=30:
        raise ValueError('trust lifetime must be 1–30 days')
    now=int(time.time()) if now is None else now
    root_id=key_id(root_private.public_key())
    m={'schema':'arf-trust/1','root_id':root_id,'project':project,'generation':generation,
       'created':now,'expires':now+valid_days*86400,'release_keys':sorted(release_keys)}
    _validate(m,root_id,project,generation,now)
    return sign(m,root_private)

def verify_policy(raw,root_public,project,generation,now=None):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_POLICY:
        raise IntegrityError('trust policy size bound')
    try:
        e=json.loads(raw,object_pairs_hook=_unique)
        if type(e) is not dict or set(e)!={'signed','signature'} or type(e['signature']) is not str or len(e['signature'])!=128:
            raise IntegrityError('invalid trust envelope')
        m=e['signed'];serialized=canonical(m)
        root_public.verify(bytes.fromhex(e['signature']),serialized)
        root_id=key_id(root_public)
        keys=_validate(m,root_id,project,generation,int(time.time()) if now is None else now)
        return Trust('root:'+root_id+':'+project,generation,digest(serialized),m['expires'],keys)
    except (InvalidSignature,KeyError,TypeError,ValueError,OverflowError,RecursionError) as exc:
        if isinstance(exc,IntegrityError):raise
        raise IntegrityError('invalid root trust policy') from exc
