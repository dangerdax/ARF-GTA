"""Bounded streaming chunk inventories with fixed and native CDC layouts."""
import ctypes as C
import hashlib
from functools import lru_cache
from pathlib import Path
from importlib.machinery import EXTENSION_SUFFIXES

def _installed_library():
    for suffix in EXTENSION_SUFFIXES:
        path=Path(__file__).with_name("_gear"+suffix)
        if path.is_file():return path
    return None

def _library():
    installed=_installed_library()
    if installed is not None:return installed
    from evaluation.download_fusion.chunker import LIB
    return LIB

def build():
    """Source checkout compiles; wheel uses its bundled native code."""
    if _installed_library() is None:
        from evaluation.download_fusion.chunker import build as source_build
        source_build()

MIB=1024*1024
BLOCK=MIB
ZERO_BLOCK=bytes(BLOCK)
MIN=256*1024
MAX=4*MIB
MAX_ARTIFACT=50*1024*MIB
MAX_REFERENCE=8*MIB # bounded whole-reference alpha; independent of streaming artifact limit
MAX_RECORDS=MAX_ARTIFACT//MIN+2
MAX_METADATA=32*MIB
_native=None

def _split(data):
    global _native
    if _native is None:
        _native=C.CDLL(str(_library()))
        _native.gear_split.argtypes=[C.c_char_p,C.c_size_t,C.c_size_t,C.c_size_t,C.c_size_t,C.POINTER(C.c_size_t),C.c_size_t]
        _native.gear_split.restype=C.c_size_t
    out=(C.c_size_t*(len(data)//MIN+2))()
    n=_native.gear_split(data,len(data),MIN,BLOCK,MAX,out,len(out))
    if not n or out[n-1]!=len(data):raise ValueError('invalid native chunk result')
    return list(out[:n])

@lru_cache(maxsize=16)
def _zero_boundaries(n):
    return tuple(_split(bytes(n)))

@lru_cache(maxsize=16)
def _zero_digest(n):
    return hashlib.sha256(bytes(n)).hexdigest()

def _all_zero(data):
    # Equality proves zero bytes; no assumptions from sparse filesystem metadata.
    return data==bytes(len(data))

def iterate(f,method):
    """Yield offset, bytes; carry unfinished CDC tail across read boundaries."""
    f.seek(0);offset=0
    if method=='fixed':
        while part:=f.read(BLOCK):
            yield offset,part;offset+=len(part)
        return
    if method!='cdc':raise ValueError('unsupported chunk method')
    carry=b''
    while True:
        block=f.read(MAX);data=carry+block
        if not data:return
        ends=_zero_boundaries(len(data)) if _all_zero(data) else _split(data)
        # Last segment may be incomplete; reprocess from its boundary.
        emit=ends if not block else ends[:-1]
        start=0
        for end in emit:
            part=data[start:end];yield offset,part
            offset+=len(part);start=end
        carry=data[start:]
        if not block:return

def sha(data):return hashlib.sha256(data).hexdigest()

def file_sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        while data:=f.read(BLOCK):h.update(data)
    return h.hexdigest()

def inventory(f,method):
    return [[off,len(b),_zero_digest(len(b)) if _all_zero(b) else sha(b)] for off,b in iterate(f,method)]
