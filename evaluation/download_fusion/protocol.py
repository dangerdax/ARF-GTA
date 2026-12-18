"""Research download protocol: authenticated manifest, content reuse, exact artifact.
Loopback only; no TLS, public-server controls, or release-signature infrastructure.
"""
import ctypes as C
import ctypes.util
import gzip
import hashlib
import hmac
import json
import os
from pathlib import Path
import socket
import struct
import tempfile
import zstandard as zstd
from .chunker import chunk, MAX

MAX_ARTIFACT=64*1024*1024
MAX_FRAME=MAX_ARTIFACT+1024*1024
MAX_CHUNKS=MAX_ARTIFACT//(16*1024)+2
MODES=("whole_raw","whole_gzip","whole_zstd","fixed_zstd","cdc_zstd","cdc_lz4","dual_zstd","fusion","fusion_balanced")

def sha(data):return hashlib.sha256(data).hexdigest()
def encode(obj):return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def seal(key,obj):return hmac.new(key,encode(obj),hashlib.sha256).hexdigest()

_lz4=None
def lz4():
    global _lz4
    if _lz4 is None:
        lib=C.CDLL(ctypes.util.find_library('lz4') or 'liblz4.so.1')
        lib.LZ4_compressBound.argtypes=[C.c_int];lib.LZ4_compressBound.restype=C.c_int
        lib.LZ4_compress_default.argtypes=[C.c_char_p,C.c_void_p,C.c_int,C.c_int];lib.LZ4_compress_default.restype=C.c_int
        lib.LZ4_decompress_safe.argtypes=[C.c_char_p,C.c_void_p,C.c_int,C.c_int];lib.LZ4_decompress_safe.restype=C.c_int
        _lz4=lib
    return _lz4

def compress(data,codec):
    if codec=='raw':return data
    if codec=='gzip':return gzip.compress(data,compresslevel=6,mtime=0)
    if codec=='zstd':return zstd.ZstdCompressor(level=3).compress(data)
    if codec=='lz4':
        lib=lz4();out=C.create_string_buffer(lib.LZ4_compressBound(len(data)))
        n=lib.LZ4_compress_default(data,out,len(data),len(out))
        if not n:raise ValueError('lz4 compression failed')
        return out.raw[:n]
    raise ValueError('unknown codec')

def decompress(data,codec,n):
    if type(n) is not int or not 0<=n<=MAX_ARTIFACT:raise ValueError('invalid raw size')
    if codec=='raw':raw=data
    elif codec=='gzip':
        # Bounded decoding: never expand beyond the authenticated expected size.
        import zlib
        d=zlib.decompressobj(16+zlib.MAX_WBITS);raw=d.decompress(data,n+1)
        if not d.eof or d.unused_data or d.unconsumed_tail:raise ValueError('invalid gzip stream')
    elif codec=='zstd':
        # Require exact declared content size; bound dictionary/window use.
        params=zstd.get_frame_parameters(data)
        if params.content_size!=n or params.window_size>MAX_ARTIFACT:raise ValueError('invalid zstd frame')
        raw=zstd.ZstdDecompressor(max_window_size=MAX_ARTIFACT).decompress(data,max_output_size=n,allow_extra_data=False)
    elif codec=='lz4':
        out=C.create_string_buffer(max(n,1));size=lz4().LZ4_decompress_safe(data,out,len(data),n)
        if size!=n:raise ValueError('invalid lz4 stream')
        raw=out.raw[:size]
    else:raise ValueError('unknown codec')
    if len(raw)!=n:raise ValueError('decoded size mismatch')
    return raw

class Link:
    def __init__(self,sock):self.sock=sock;self.sent=0;self.received=0
    def exact(self,n):
        out=bytearray()
        while len(out)<n:
            b=self.sock.recv(min(n-len(out),1024*1024))
            if not b:raise EOFError('incomplete transfer')
            out.extend(b)
        self.received+=n
        return bytes(out)
    def recv(self):
        n=struct.unpack('!I',self.exact(4))[0]
        if n>MAX_FRAME:raise ValueError('frame too big')
        return self.exact(n)
    def send(self,b):
        if len(b)>MAX_FRAME:raise ValueError('frame too big')
        self.sock.sendall(struct.pack('!I',len(b)));self.sock.sendall(b);self.sent+=4+len(b)
    def obj(self):return json.loads(self.recv())
    def sendobj(self,obj):self.send(encode(obj))

# Explicit engineering priors, not benchmark results. Wire delay modeled at a
# caller-supplied bandwidth, plus approximate decoding CPU. Publication CPU is
# accounted separately. The optimizer never uses holdout measurements.
DECODE_BYTES_PER_SECOND={'raw':float('inf'),'zstd':500e6,'lz4':1000e6}
def score(codec,payload,n,bps,overhead=100):
    return (len(payload)+overhead)/bps+n/DECODE_BYTES_PER_SECOND[codec]

def manifest_frame(envelopes):
    raw=encode(envelopes);packed=compress(raw,'zstd')
    return b'Z'+packed if len(packed)<len(raw) else b'J'+raw

def send_manifests(link,envelopes):
    link.send(manifest_frame(envelopes))

def recv_manifests(link):
    payload=link.recv()
    if not payload:raise ValueError('manifest empty')
    if payload[:1]==b'Z':
        n=zstd.get_frame_parameters(payload[1:]).content_size
        if not 0<n<=8*1024*1024:raise ValueError('manifest too large')
        raw=decompress(payload[1:],'zstd',n)
    elif payload[:1]==b'J':
        raw=payload[1:]
        if len(raw)>8*1024*1024:raise ValueError('manifest too large')
    else:raise ValueError('manifest codec')
    return json.loads(raw)

class Published:
    def __init__(self,data,key,mode,version='v1',link_mbps=100):
        if mode not in MODES or not 0<len(data)<=MAX_ARTIFACT or not 0<link_mbps<=100000:raise ValueError('publication bounds')
        self.mode=mode;self.bps=link_mbps*1e6/8;self.variants={}
        self.adaptive=mode in ('fusion','fusion_balanced','dual_zstd')
        self.cost=(lambda codec,payload,n,bps:len(payload)+100) if mode in ('fusion','dual_zstd') else score
        artifact_sha=sha(data)
        def variant(method):
            parts=[] if method=='none' else chunk(data,method)
            m=dict(schema='arf-download/1',version=version,size=len(data),sha256=artifact_sha,chunker=method,chunks=[dict(id=sha(p),size=len(p)) for p in parts])
            items={}
            for part,record in zip(parts,m['chunks']):
                ident=record['id']
                if ident in items:continue
                opts=('raw','zstd','lz4') if mode in ('fusion','fusion_balanced') else ('lz4',) if mode=='cdc_lz4' else ('zstd',)
                cand=[(c,compress(part,c)) for c in opts]
                items[ident]=min(cand,key=lambda v:self.cost(*v,len(part),self.bps))
            self.variants[method]=(m,{'manifest':m,'mac':seal(key,m)},items)
        methods=['none','fixed','cdc'] if self.adaptive else ['none'] if mode.startswith('whole_') else ['fixed'] if mode=='fixed_zstd' else ['cdc']
        for method in methods:variant(method)
        self.manifest,self.signed,self.items=self.variants[methods[-1]]
        self.whole=None
        if 'none' in methods:
            opts=('raw','zstd','lz4') if mode in ('fusion','fusion_balanced') else ('zstd',) if mode=='dual_zstd' else (mode.split('_')[1],)
            # gzip not part of adaptive policy.
            candidates=[(c,compress(data,c)) for c in opts]
            self.whole=min(candidates,key=lambda v:self.cost(*v,len(data),self.bps)) if self.adaptive else candidates[0]
        offers=[('cdc',),('none',),('fixed','cdc','none')] if self.adaptive else [tuple(self.variants)]
        self.frames={offer:manifest_frame([self.variants[m][1] for m in offer]) for offer in offers}

    def send(self,link,token):
        hello=link.obj()
        if type(hello) is not dict or type(hello.get('token')) is not str or not hmac.compare_digest(hello['token'],token):
            raise PermissionError('download denied')
        if self.adaptive:
            # Cold installs need no chunk manifest. Explicit resumable mode
            # uses one stable CDC scheme, even when cache is initially empty.
            offered=['cdc'] if hello.get('chunks_only') else ['none'] if not hello.get('has_cache') else ['fixed','cdc','none']
        else:offered=list(self.variants)
        link.send(self.frames[tuple(offered)])
        request=link.obj()
        if type(request) is not dict:raise ValueError('invalid variant request')
        by_method=request.get('need_by_method')
        if not isinstance(by_method,dict) or set(by_method)!=set(offered):raise ValueError('invalid variant request')
        costs={}
        for method in offered:
            m,_,items=self.variants[method];ids=by_method[method]
            if not isinstance(ids,list) or len(ids)>MAX_CHUNKS or any(type(i) is not str or i not in items for i in ids) or len(ids)!=len(set(ids)):
                raise ValueError('invalid chunk request')
            sizes={x['id']:x['size'] for x in m['chunks']}
            if method=='none':
                costs[method]=self.cost(*self.whole,m['size'],self.bps) if self.adaptive else len(self.whole[1])
            else:costs[method]=sum(self.cost(*items[i],sizes[i],self.bps) for i in ids)
        method=min(offered,key=lambda method:costs[method])
        m,_,items=self.variants[method];ids=by_method[method]
        if method=='none':
            link.sendobj({'kind':'full','count':1,'chunker':method})
            codec,body=self.whole;link.sendobj({'id':m['sha256'],'codec':codec});link.send(body)
        else:
            link.sendobj({'kind':'chunks','count':len(ids),'chunker':method})
            for i in ids:
                codec,body=items[i];link.sendobj({'id':i,'codec':codec});link.send(body)
        return {'full':method=='none','missing':len(ids),'chunker':method}

class Cache(dict):
    def has_entries(self):return bool(self)
    def put(self,key,data):self[key]=data

class DiskCache:
    def __init__(self,root):self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
    def has_entries(self):return any(self.root.iterdir())
    def get(self,key):
        try:
            p=self.root/key
            if p.stat().st_size>MAX:return None
            return p.read_bytes()
        except FileNotFoundError:return None
    def put(self,key,data):
        with tempfile.NamedTemporaryFile(dir=self.root,delete=False) as f:
            p=Path(f.name);f.write(data);f.flush()
        try:os.replace(p,self.root/key)
        finally:p.unlink(missing_ok=True)

def checked_manifest(envelope,key,pin):
    m=envelope['manifest']
    if not hmac.compare_digest(envelope['mac'],seal(key,m)):raise ValueError('manifest authentication failed')
    if m['schema']!='arf-download/1' or m['sha256']!=pin or type(m['size']) is not int or not 0<m['size']<=MAX_ARTIFACT:
        raise ValueError('unexpected artifact')
    if m['chunker'] not in ('none','fixed','cdc') or not isinstance(m['chunks'],list) or len(m['chunks'])>MAX_CHUNKS:raise ValueError('invalid manifest')
    if m['chunker']=='none':
        if m['chunks']:raise ValueError('unexpected chunks')
    else:
        if sum(r['size'] for r in m['chunks'])!=m['size']:raise ValueError('invalid manifest length')
        sizes={}
        for r in m['chunks']:
            i,n=r['id'],r['size']
            if type(i) is not str or len(i)!=64 or any(c not in '0123456789abcdef' for c in i) or type(n) is not int or not 0<n<=MAX:raise ValueError('invalid chunk')
            if i in sizes and sizes[i]!=n:raise ValueError('conflicting chunk size')
            sizes[i]=n
    return m

def download(port,token,key,pin,cache=None,*,chunks_only=False,interrupt_after=None):
    if cache is None:cache=Cache()
    with socket.create_connection(('127.0.0.1',port),timeout=10) as sock:
        link=Link(sock);link.sendobj({'token':token,'has_cache':cache.has_entries(),'chunks_only':chunks_only})
        envelopes=recv_manifests(link)
        if not isinstance(envelopes,list) or not 1<=len(envelopes)<=3:raise ValueError('manifest variants')
        manifests={};have={};need_by_method={};seen={}
        for envelope in envelopes:
            m=checked_manifest(envelope,key,pin);method=m['chunker']
            if method in manifests:raise ValueError('duplicate variant')
            manifests[method]=m
            sizes={r['id']:r['size'] for r in m['chunks']}
            for ident,n in sizes.items():
                if ident not in seen:
                    raw=cache.get(ident)
                    seen[ident]=raw if type(raw) is bytes and len(raw)==n and sha(raw)==ident else None
                raw=seen[ident]
                if raw is not None and len(raw)==n:have[ident]=raw
            need_by_method[method]=[i for i in sizes if i not in have]
        link.sendobj({'need_by_method':need_by_method})
        plan=link.obj();method=plan['chunker']
        if method not in manifests:raise ValueError('invalid plan variant')
        m=manifests[method];need=need_by_method[method];sizes={r['id']:r['size'] for r in m['chunks']}
        if plan['kind']=='full' and plan['count']==1 and method=='none':
            h=link.obj()
            if h['id']!=pin:raise ValueError('unexpected full record')
            artifact=decompress(link.recv(),h['codec'],m['size'])
        elif plan['kind']=='chunks' and plan['count']==len(need) and method!='none':
            remaining=set(need)
            for i in range(len(need)):
                h=link.obj();ident=h['id']
                if ident not in remaining:raise ValueError('unexpected/duplicate chunk')
                raw=decompress(link.recv(),h['codec'],sizes[ident])
                if sha(raw)!=ident:raise ValueError('chunk digest mismatch')
                have[ident]=raw;cache.put(ident,raw);remaining.remove(ident)
                if interrupt_after is not None and i+1>=interrupt_after:raise InterruptedError('simulated interruption')
            artifact=b''.join(have[r['id']] for r in m['chunks'])
        else:raise ValueError('invalid plan')
        if len(artifact)!=m['size'] or sha(artifact)!=pin:raise ValueError('artifact digest mismatch')
        return artifact,{'wire_bytes':link.sent+link.received,'missing':len(need),'chunks':len(m['chunks']),'plan':plan['kind'],'chunker':method}
