"""Release/3 exact-base reference Zstd, bounded in-memory engineering alpha.

Manifest signature/trust, expiry, release pin and output commit are the caller's
responsibility. Unlike streaming whole/range paths this representation covers
one bounded base and one bounded target only; no external dictionary retrieval.
"""
import os
import stat
import zstandard as zstd
from .chunks import MAX_REFERENCE,sha
from .metadata import IntegrityError

LEVEL=9

def dictionary(base):
    return zstd.ZstdCompressionDict(base,dict_type=zstd.DICT_TYPE_RAWCONTENT)

def bounded_file(path):
    # Operator-selected publication inputs; read at most the reference limit
    # plus one byte, and reject non-regular files without blocking on FIFOs.
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_NONBLOCK',0))
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode):raise ValueError('reference input must be regular file')
        if not 0<st.st_size<=MAX_REFERENCE:return None
        data=f.read(MAX_REFERENCE+1)
        return data if len(data)==st.st_size and len(data)<=MAX_REFERENCE else None

def verify_local_base(previous,info):
    if previous is None or os.fstat(previous.fileno()).st_size!=info['base_size']:return None
    try:
        previous.seek(0);data=previous.read(info['base_size']+1)
        if len(data)!=info['base_size'] or sha(data)!=info['base_sha256']:return None
        return data
    except OSError:return None

def _frame(patch,expected):
    try:
        p=zstd.get_frame_parameters(patch)
        if p.content_size!=expected or p.window_size>MAX_REFERENCE or p.dict_id!=0:
            raise IntegrityError('reference frame size/window/dictionary mismatch')
    except zstd.ZstdError as exc:raise IntegrityError('invalid reference frame') from exc

class _VerifiedDictionary:
    # Private evidence object, not a security boundary against arbitrary code
    # running in this process. The constructor alone hashes exact immutable bytes.
    __slots__=('_data','_digest')
    def __init__(self,data,size,digest):
        if hasattr(self,'_data'):raise AttributeError('immutable verified dictionary')
        if type(data) is not bytes or not 0<len(data)==size<=MAX_REFERENCE or sha(data)!=digest:
            raise IntegrityError('reference base mismatch')
        object.__setattr__(self,'_data',data)
        object.__setattr__(self,'_digest',digest)
    def __setattr__(self,name,value):raise AttributeError('immutable verified dictionary')
    def __delattr__(self,name):raise AttributeError('immutable verified dictionary')

def _verify_dictionary(data,size,digest):
    try:return _VerifiedDictionary(data,size,digest)
    except IntegrityError:return None

def decode_reference(base,patch,info,target_size,target_sha256):
    if (not isinstance(base,bytes) or not isinstance(patch,bytes) or
        not 0<len(base)==info['base_size']<=MAX_REFERENCE or
        not 0<len(patch)==info['size']<target_size<=MAX_REFERENCE or
        sha(base)!=info['base_sha256'] or sha(patch)!=info['sha256']):
        raise IntegrityError('reference base or encoded body mismatch')
    return _decode_reference_frame(base,patch,target_size,target_sha256)

def _decode_verified_reference(proof,patch,info,target_size,target_sha256):
    if (type(proof) is not _VerifiedDictionary or not isinstance(patch,bytes) or
        not 0<len(proof._data)==info['base_size']<=MAX_REFERENCE or proof._digest!=info['base_sha256'] or
        not 0<len(patch)==info['size']<target_size<=MAX_REFERENCE or sha(patch)!=info['sha256']):
        raise IntegrityError('reference proof or encoded body mismatch')
    return _decode_reference_frame(proof._data,patch,target_size,target_sha256)

def _decode_reference_frame(base,patch,target_size,target_sha256):
    _frame(patch,target_size)
    try:
        data=zstd.ZstdDecompressor(dict_data=dictionary(base),max_window_size=MAX_REFERENCE).decompress(
            patch,max_output_size=target_size,allow_extra_data=False)
    except zstd.ZstdError as exc:raise IntegrityError('invalid reference stream') from exc
    if len(data)!=target_size or sha(data)!=target_sha256:raise IntegrityError('reference target mismatch')
    return data

def make_reference(directory,base_path,target_size,target_sha256,encodings,min_savings_pct):
    if target_size>MAX_REFERENCE:return None,'target-above-reference-limit'
    base=bounded_file(base_path)
    if base is None:return None,'base-outside-reference-limit'
    base_hash=sha(base)
    if base_hash==target_sha256:return None,'identical-base'
    target=bounded_file(directory/'artifact')
    if target is None or len(target)!=target_size or sha(target)!=target_sha256:
        raise IntegrityError('staged target changed')
    # Default level-9 search table under-covered larger random bases in
    # the first holdout. Keep level/window and chain budget, increase only
    # the hash table for bounded bases above 4 MiB.
    table={'hash_log':23} if len(base)>MAX_REFERENCE//2 else {}
    params=zstd.ZstdCompressionParameters.from_level(LEVEL,window_log=23,enable_ldm=False,**table)
    patch=zstd.ZstdCompressor(compression_params=params,dict_data=dictionary(base)).compress(target)
    independent=encodings.get('whole',{}).get('size',target_size)
    if len(patch)>=target_size or len(patch)*100>independent*(100-min_savings_pct):
        return None,'insufficient-reference-savings'
    info={'base_size':len(base),'base_sha256':base_hash,'size':len(patch),'sha256':sha(patch)}
    # Never publish an unverified encoder output; exact roundtrip before sign.
    if decode_reference(base,patch,info,target_size,target_sha256)!=target:
        raise IntegrityError('publisher reference roundtrip mismatch')
    with open(directory/'pack-reference','xb') as f:
        f.write(patch);f.flush();os.fsync(f.fileno())
    return info,'retained'
