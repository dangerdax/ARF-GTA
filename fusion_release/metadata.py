"""Alpha immutable release envelope using standard Ed25519 signatures.

This is NOT a TUF implementation or a complete update/signing PKI. Clients
require an out-of-band trusted public key, immutable metadata ID, artifact
SHA-256, project, and version. No mutable 'latest' endpoint.
"""
import hashlib
import json
import re
import time
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from .chunks import BLOCK,MAX,MIN,MAX_METADATA,MAX_RECORDS,MAX_ARTIFACT,MAX_REFERENCE

HEX=re.compile(r'[a-f0-9]{64}\Z')
PROJECT=re.compile(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}\Z')
class IntegrityError(ValueError):pass

def canonical(obj):return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')
def digest(b):return hashlib.sha256(b).hexdigest()
def hex32(x):return isinstance(x,str) and HEX.fullmatch(x) is not None
def key_id(key):return digest(key.public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw))

def private_from_pem(data):
    k=serialization.load_pem_private_key(data,password=None)
    if not isinstance(k,Ed25519PrivateKey):raise IntegrityError('Ed25519 private key required')
    return k

def public_from_pem(data):
    k=serialization.load_pem_public_key(data)
    if not isinstance(k,Ed25519PublicKey):raise IntegrityError('Ed25519 public key required')
    return k

def sign(m,private):
    raw=canonical(m)
    return canonical({'signed':m,'signature':private.sign(raw).hex()})

def _unique(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise IntegrityError('duplicate metadata field')
        d[k]=v
    return d

def verify(envelope,public,release_id,pin,project,version,now=None):
    if not 0<len(envelope)<=MAX_METADATA or not hex32(release_id) or not hex32(pin):
        raise IntegrityError('metadata bounds or pins')
    try:
        e=json.loads(envelope,object_pairs_hook=_unique)
        if type(e) is not dict or set(e)!={'signed','signature'}:raise IntegrityError('wrong envelope')
        m=e['signed'];raw=canonical(m)
        if digest(raw)!=release_id:raise IntegrityError('metadata ID mismatch')
        if type(e['signature']) is not str or len(e['signature'])!=128:raise IntegrityError('invalid signature encoding')
        public.verify(bytes.fromhex(e['signature']),raw)
        base={'schema','project','version','created','expires','size','sha256','key_id','layouts'}
        if type(m) is not dict or m.get('schema') not in ('arf-release/1','arf-release/2','arf-release/3','arf-release/4','arf-release/5') or set(m)!=(base|{'encodings','segments'} if m.get('schema') in ('arf-release/4','arf-release/5') else base|{'encodings','reference'} if m.get('schema')=='arf-release/3' else base|{'encodings'} if m.get('schema')=='arf-release/2' else base):
            raise IntegrityError('invalid metadata fields')
        if m['project']!=project or not PROJECT.fullmatch(project) or m['version']!=version or type(version) is not int or type(m['version']) is not int or not 1<=version<=2**63-1:
            raise IntegrityError('project/version mismatch')
        if m['sha256']!=pin or m['key_id']!=key_id(public):raise IntegrityError('artifact or signer pin mismatch')
        now=int(time.time()) if now is None else now
        if type(m['created']) is not int or type(m['expires']) is not int or not m['created']<=now<m['expires'] or m['expires']-m['created']>90*86400:
            raise IntegrityError('release metadata expired or not yet valid')
        if type(m['size']) is not int or not 0<m['size']<=MAX_ARTIFACT:raise IntegrityError('artifact size bound')
        layouts=m['layouts']
        if type(layouts) is not dict or set(layouts)!={'fixed','cdc'}:raise IntegrityError('unsupported layouts')
        for method,rows in layouts.items():
            if type(rows) is not list or not 0<len(rows)<=MAX_RECORDS:raise IntegrityError('inventory length bound')
            offset=0
            for i,row in enumerate(rows):
                if type(row) is not list or len(row)!=3:raise IntegrityError('invalid inventory entry')
                off,n,h=row
                if type(off) is not int or off!=offset or type(n) is not int or not 0<n<=MAX or not hex32(h):
                    raise IntegrityError('invalid chunk extent/digest')
                last=i==len(rows)-1
                if method=='fixed' and (n>BLOCK or (not last and n!=BLOCK)):
                    raise IntegrityError('invalid fixed extent')
                if method=='cdc' and not last and n<MIN:raise IntegrityError('invalid CDC extent')
                offset+=n
                if offset>m['size']:raise IntegrityError('chunk coverage overflow')
            if offset!=m['size']:raise IntegrityError('incomplete coverage')
        if m['schema'] in ('arf-release/2','arf-release/3','arf-release/4','arf-release/5'):
            enc=m['encodings']
            if type(enc) is not dict or not set(enc)<= {'fixed','cdc','whole'}:
                raise IntegrityError('invalid encoding methods')
            for method,info in enc.items():
                fields={'size','sha256'} if method=='whole' else {'size','sha256','lengths'}
                if type(info) is not dict or set(info)!=fields or type(info['size']) is not int or not 0<info['size']<m['size'] or not hex32(info['sha256']):
                    raise IntegrityError('invalid representation')
                if method!='whole':
                    lengths=info['lengths'];rows=layouts[method]
                    if type(lengths) is not list or len(lengths)!=len(rows) or any(type(n) is not int or not 0<n<=row[1] for n,row in zip(lengths,rows)) or sum(lengths)!=info['size']:
                        raise IntegrityError('invalid encoded chunk inventory')
        if m['schema']=='arf-release/3':
            ref=m['reference']
            if (type(ref) is not dict or set(ref)!={'base_size','base_sha256','size','sha256'}
                or type(ref['base_size']) is not int or not 0<ref['base_size']<=MAX_REFERENCE
                or type(ref['size']) is not int or not 0<ref['size']<m['size']<=MAX_REFERENCE
                or not hex32(ref['base_sha256']) or not hex32(ref['sha256'])
                or ref['base_sha256']==m['sha256']):
                raise IntegrityError('invalid exact-base reference representation')
            # A reference is conditional, never a substitute for independent whole.
            if 'whole' in m['encodings'] and ref['size']>=m['encodings']['whole']['size']:
                raise IntegrityError('reference is not smaller than independent whole encoding')
        if m['schema'] in ('arf-release/4','arf-release/5'):
            from .segments import validate_segments
            validate_segments(m['segments'],m['size'],version,pin,m['encodings'])
            if m['segments']['base_release']==release_id:raise IntegrityError('self reference')
        return m
    except (InvalidSignature,KeyError,TypeError,ValueError,OverflowError,RecursionError) as exc:
        if isinstance(exc,IntegrityError):raise
        raise IntegrityError('invalid release signature or metadata') from exc
