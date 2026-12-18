"""Release/2 encodings. Zstd data is never an authority: signed bounds + SHA-256 are."""
import hashlib
import io
import os
import zstandard as zstd
from .chunks import BLOCK,MAX,ZERO_BLOCK,sha
from .metadata import IntegrityError

# Conservative maximum native decoder window (bytes for explicit header check).
WINDOW=8*BLOCK
LEVEL=3

def encode_frame(data,compressor):
    packed=compressor.compress(data)
    return packed if len(packed)<len(data) else data

def decode_frame(data,expected):
    if not 0<len(data)<=expected<=MAX:raise IntegrityError('invalid frame extent')
    if len(data)==expected:return data
    try:
        params=zstd.get_frame_parameters(data)
        if params.content_size!=expected or params.window_size>WINDOW or params.dict_id!=0:
            raise IntegrityError('invalid compressed frame size/window/dictionary')
        decoded=zstd.ZstdDecompressor(max_window_size=WINDOW).decompress(data,max_output_size=expected,allow_extra_data=False)
    except zstd.ZstdError as exc:raise IntegrityError('invalid compressed frame') from exc
    if len(decoded)!=expected:raise IntegrityError('compressed frame length mismatch')
    return decoded

def make_packs(directory,layouts,size,min_savings_pct=8):
    """Precompute candidates once, retaining only representations with actual byte savings."""
    if type(min_savings_pct) is not int or not 1<=min_savings_pct<=90:raise ValueError('representation savings threshold must be 1–90 percent')
    threshold=100-min_savings_pct
    directory=os.fspath(directory);source=os.path.join(directory,'artifact')
    result={}
    compressor=zstd.ZstdCompressor(level=LEVEL,write_content_size=True)
    for method,rows in layouts.items():
        path=os.path.join(directory,'pack-'+method);lengths=[];h=hashlib.sha256()
        with open(source,'rb') as src,open(path,'wb') as out:
            for off,n,_ in rows:
                data=src.read(n)
                if len(data)!=n:raise OSError('artifact changed during encoding')
                packed=encode_frame(data,compressor)
                lengths.append(len(packed));h.update(packed);out.write(packed)
            out.flush();os.fsync(out.fileno())
        total=sum(lengths)
        if total*100<=size*threshold:
            result[method]={'size':total,'sha256':h.hexdigest(),'lengths':lengths}
        else:os.unlink(path)
    path=os.path.join(directory,'pack-whole')
    # Known size writes frame content size; 2 MiB window at level 3 is typically
    # enough. Validate actual header so publisher never emits an unsupported frame.
    with open(source,'rb') as src,open(path,'wb') as out:
        _,total=compressor.copy_stream(src,out,size=size,read_size=BLOCK,write_size=BLOCK)
        out.flush();os.fsync(out.fileno())
    if total*100<=size*threshold:
        h=hashlib.sha256()
        with open(path,'rb') as f:
            params=zstd.get_frame_parameters(f.read(18))
            if params.content_size!=size or params.window_size>WINDOW or params.dict_id!=0:
                raise IntegrityError('unsupported whole compression frame parameters')
            f.seek(0)
            while b:=f.read(BLOCK):h.update(b)
        result['whole']={'size':total,'sha256':h.hexdigest()}
    else:os.unlink(path)
    return result

class BoundedEncodedSource:
    """Only signed byte count can be consumed; digest the exact encoded body."""
    def __init__(self,read,size,prefix):
        self.read_remote=read;self.remaining=size-len(prefix);self.prefix=prefix
        self.digest=hashlib.sha256(prefix);self.closed=False
    def read(self,n=-1):
        if self.closed:raise ValueError('closed encoded source')
        if n<0:n=BLOCK
        n=min(n,BLOCK)
        if n==0:return b''
        data=self.prefix[:n];self.prefix=self.prefix[len(data):]
        remain=min(n-len(data),self.remaining)
        if remain:
            chunk=self.read_remote(remain)
            if len(chunk)!=remain:raise IntegrityError('truncated encoded body')
            self.digest.update(chunk);self.remaining-=len(chunk);data+=chunk
        return data
    def close(self):self.closed=True

def decode_whole(read,encoded,raw_size,out):
    """Streaming single-body decoding; bound frame window, exact output and encoded digest."""
    if not 0<encoded['size']<raw_size:raise IntegrityError('invalid whole encoded extent')
    prefix=read(min(18,encoded['size']))
    try:
        params=zstd.get_frame_parameters(prefix)
        if params.content_size!=raw_size or params.window_size>WINDOW or params.dict_id!=0:
            raise IntegrityError('whole frame size/window/dictionary mismatch')
        source=BoundedEncodedSource(read,encoded['size'],prefix)
        out.seek(0);out.truncate(0)
        with zstd.ZstdDecompressor(max_window_size=WINDOW).stream_reader(source,read_size=BLOCK,read_across_frames=True,closefd=False) as reader:
            remaining=raw_size
            while remaining:
                data=reader.read(min(BLOCK,remaining))
                if not data:raise IntegrityError('short whole decoded output')
                if data==ZERO_BLOCK[:len(data)]:out.seek(len(data),os.SEEK_CUR)
                else:out.write(data)
                remaining-=len(data)
            if reader.read(1):raise IntegrityError('decoded output exceeds signed extent')
        if source.remaining or source.prefix or source.digest.hexdigest()!=encoded['sha256']:
            raise IntegrityError('encoded body digest/coverage mismatch')
        out.truncate(raw_size);out.flush();os.fsync(out.fileno())
    except zstd.ZstdError as exc:raise IntegrityError('invalid whole compression frame') from exc
