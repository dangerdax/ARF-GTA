"""Independent operator witness for exact ACL approval and retained checkpoint lineage.

The newest approval, signing key and origin configuration live outside the
mutable state trust domain. This is not a distributed log, nor a proof of an
unanchored tail's authenticity.
"""
import json
import os
import stat
from pathlib import Path
from cryptography.exceptions import InvalidSignature
from .metadata import canonical, digest, hex32, key_id, sign, _unique, PROJECT
from .security_state import verify_snapshot

MAX_APPROVAL=4096
MAX_EXPORT=40*1024*1024

def bounded_file(path, limit):
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0))
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size>limit:raise ValueError('witness file bounds')
        raw=f.read(limit+1)
    if not 0<len(raw)<=limit:raise ValueError('witness file bounds')
    return raw

def _positive(n):
    return type(n) is int and 1<=n<=2**63-1

def _policy(p):
    if type(p) is not dict or set(p)!={'generation','fingerprint'} or not _positive(p['generation']) or not hex32(p['fingerprint']):
        raise ValueError('witness policy identity')
    return p

def _head(h):
    if type(h) is not dict or set(h)!={'sequence','digest'} or not _positive(h['sequence']) or not hex32(h['digest']):
        raise ValueError('witness head')
    return h

def validate_export(export):
    if type(export) is not dict or set(export)!={'schema','policy','journal'} or export['schema']!='arf-security-export/1':
        raise ValueError('witness export schema')
    p=_policy(export['policy']);s=export['journal']
    verify_snapshot(s)
    if s['generation']!=p['generation'] or not s['events'] or s['events'][-1]['event']['generation']!=p['generation']:
        raise ValueError('witness export generation')
    _head(s['head'])
    return export

def checkpoint(export):
    e=validate_export(export)
    return dict(policy=e['policy'],capacity=e['journal']['capacity'],head=e['journal']['head'])

def _body(b, public, origin_id):
    fields={'schema','origin_id','key_id','checkpoint','approved_policy','previous'}
    if type(b) is not dict or set(b)!=fields or b['schema']!='arf-origin-witness/1' or not isinstance(origin_id,str) or not PROJECT.fullmatch(origin_id) or b['origin_id']!=origin_id or b['key_id']!=key_id(public):
        raise ValueError('witness identity')
    c=b['checkpoint'];p=_policy(b['approved_policy'])
    if type(c) is not dict or set(c)!={'policy','capacity','head'} or type(c['capacity']) is not int or not 1<=c['capacity']<=65536:
        raise ValueError('witness checkpoint')
    old=_policy(c['policy']);_head(c['head'])
    if p['generation']<old['generation'] or (p['generation']==old['generation'] and p!=old):
        raise ValueError('witness approval rollback/conflict')
    if b['previous'] is not None and not hex32(b['previous']):raise ValueError('witness predecessor')
    return b

def verify_approval(raw,public,origin_id):
    if not 0<len(raw)<=MAX_APPROVAL:raise ValueError('witness approval bound')
    try:
        e=json.loads(raw,object_pairs_hook=_unique)
        if type(e) is not dict or set(e)!={'signed','signature'} or type(e['signature']) is not str or len(e['signature'])!=128 or any(c not in '0123456789abcdef' for c in e['signature']):raise ValueError('witness envelope')
        b=_body(e['signed'],public,origin_id)
        public.verify(bytes.fromhex(e['signature']),canonical(b))
        if canonical(e)!=raw:raise ValueError('witness envelope must be canonical')
        return b
    except (InvalidSignature,KeyError,TypeError,RecursionError) as exc:raise ValueError('witness approval invalid') from exc

def _check_verified_lineage(policy,capacity,head,first,anchor,last_generation,body):
    # Private: callers must have validated EVERY retained record and its
    # chain before providing these projections. Public check_lineage still
    # validates the entire input export; SQLite uses the strict byte scanner.
    _policy(policy);_head(head)
    if first is None or last_generation!=policy['generation']:
        raise ValueError('witness export generation')
    c=body['checkpoint'];floor=c['policy'];approved=body['approved_policy'];h=c['head']
    if capacity!=c['capacity'] or not floor['generation']<=policy['generation']<=approved['generation']:
        raise ValueError('witness policy/capacity rollback')
    if (policy['generation']==floor['generation'] and policy!=floor) or (policy['generation']==approved['generation'] and policy!=approved):
        raise ValueError('witness ACL fingerprint conflict')
    if policy not in (floor,approved):raise ValueError('witness unapproved policy')
    seq=h['sequence']
    if seq==first[0]-1:
        if first[2]!=h['digest'] or first[1]<floor['generation']:
            raise ValueError('witness fork')
    elif first[0]<=seq<=head['sequence']:
        if anchor is None or anchor[0]!=seq or anchor[3]!=h['digest'] or anchor[1]!=floor['generation']:
            raise ValueError('witness fork')
    else:raise ValueError('witness checkpoint unavailable or restored state')
    return capacity-(head['sequence']-seq)

def check_lineage(export,body):
    e=validate_export(export);s=e['journal'];events=s['events']
    def project(row):
        event=row['event']
        return (event['sequence'],event['generation'],event['previous'],row['digest'])
    first=project(events[0]);offset=body['checkpoint']['head']['sequence']-first[0]
    anchor=project(events[offset]) if 0<=offset<len(events) else None
    return _check_verified_lineage(e['policy'],s['capacity'],s['head'],first,anchor,
                                   events[-1]['event']['generation'],body)

def issue_approval(export,approved,private,origin_id,previous=None):
    c=checkpoint(export);public=private.public_key()
    if previous is not None:
        old=verify_approval(previous,public,origin_id)
        check_lineage(export,old)
        if export['policy']!=old['approved_policy']:
            raise ValueError('previous approval not installed; witness cannot advance')
    body=dict(schema='arf-origin-witness/1',origin_id=origin_id,key_id=key_id(public),
              checkpoint=c,approved_policy=_policy(approved),previous=None if previous is None else digest(previous))
    _body(body,public,origin_id)
    return sign(body,private)

def load_export(path):
    return validate_export(json.loads(bounded_file(path,MAX_EXPORT),object_pairs_hook=_unique))

def policy_file(path):
    # Use same bounded parser as origin; the file presented to witness is trusted independently.
    from .access import parse_acl, MAX_ACL
    generation,fp,_=parse_acl(bounded_file(path,MAX_ACL),True)
    return dict(generation=generation,fingerprint=fp)

def open_witness(approval_path,public_path,origin_id):
    from .metadata import public_from_pem
    return verify_approval(bounded_file(approval_path,MAX_APPROVAL),public_from_pem(bounded_file(public_path,8192)),origin_id)
