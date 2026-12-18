"""Bounded, signed exact-base reference patch research prototype.

Offline only, independent of the release/2 wire protocol. The caller supplies
the trusted public key and exact target digest. This is not a release authority,
rollback/freshness system, CDN endpoint, or large-file streaming decoder.
"""
import json
import hashlib
import zstandard as zstd
from cryptography.exceptions import InvalidSignature
from fusion_release.metadata import canonical,hex32,IntegrityError

LIMIT=8*1024**2
MAX_META=4096

def sha(data):return hashlib.sha256(data).hexdigest()
def dictionary(base):return zstd.ZstdCompressionDict(base,dict_type=zstd.DICT_TYPE_RAWCONTENT)

def make_patch(base,target,key):
    if not isinstance(base,bytes) or not isinstance(target,bytes) or not 0<len(base)<=LIMIT or not 0<len(target)<=LIMIT:
        raise ValueError('reference prototype extent')
    # Higher compression level is a publisher-side cost, not a free gain.
    params=zstd.ZstdCompressionParameters.from_level(9,window_log=23,enable_ldm=False)
    patch=zstd.ZstdCompressor(compression_params=params,dict_data=dictionary(base)).compress(target)
    if not 0<len(patch)<len(target):raise ValueError('reference patch not smaller than raw target')
    meta=canonical({'schema':'arf-reference-patch/experimental-1','base_bytes':len(base),'base_sha256':sha(base),
                    'target_bytes':len(target),'target_sha256':sha(target),'patch_bytes':len(patch),'patch_sha256':sha(patch)})
    return meta,key.sign(meta),patch

def apply_patch(base,meta,signature,patch,public,target_pin):
    if not all(isinstance(x,bytes) for x in (base,meta,signature,patch)) or not 0<len(base)<=LIMIT or not 0<len(meta)<=MAX_META or len(signature)!=64 or not 0<len(patch)<=LIMIT or not hex32(target_pin):
        raise IntegrityError('reference patch extent')
    try:public.verify(signature,meta)
    except InvalidSignature as exc:raise IntegrityError('reference patch signature') from exc
    try:
        m=json.loads(meta)
        if canonical(m)!=meta or type(m) is not dict or set(m)!={'schema','base_bytes','base_sha256','target_bytes','target_sha256','patch_bytes','patch_sha256'}:raise ValueError('canonical fields')
        if m['schema']!='arf-reference-patch/experimental-1' or not all(type(m[k]) is int for k in ('base_bytes','target_bytes','patch_bytes')):raise ValueError('schema/extent')
        if not 0<m['base_bytes']<=LIMIT or not 0<m['patch_bytes']<m['target_bytes']<=LIMIT:raise ValueError('signed extent')
        if len(base)!=m['base_bytes'] or sha(base)!=m['base_sha256'] or len(patch)!=m['patch_bytes'] or sha(patch)!=m['patch_sha256'] or target_pin!=m['target_sha256']:raise ValueError('exact binding')
        params=zstd.get_frame_parameters(patch)
        if params.content_size!=m['target_bytes'] or params.window_size>LIMIT or params.dict_id!=0:raise ValueError('frame bounds')
        decoded=zstd.ZstdDecompressor(dict_data=dictionary(base),max_window_size=LIMIT).decompress(patch,max_output_size=m['target_bytes'],allow_extra_data=False)
        if len(decoded)!=m['target_bytes'] or sha(decoded)!=target_pin:raise ValueError('target integrity')
        return decoded
    except (ValueError,TypeError,KeyError,RecursionError,zstd.ZstdError) as exc:
        raise IntegrityError('reference patch integrity') from exc
