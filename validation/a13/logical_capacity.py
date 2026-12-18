"""Logical algorithm capacity only; no physical source/target or network timing."""
import argparse,hashlib,json,resource,tempfile,time
from pathlib import Path
import zstandard as zstd
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fusion_release.chunks import sha
from fusion_release.metadata import canonical
from fusion_release.reference import dictionary,LEVEL
from fusion_release.segments import WINDOW,validate_segments,reconstruct_windows

def run(gib,seed):
    size=gib*1024**3
    n=size//WINDOW
    changed={i*n//9 for i in range(1,9)}
    corrupt=n//10
    assert corrupt not in changed
    def old(i):return hashlib.shake_128(f'arf-logical:{seed}:{i}'.encode()).digest(WINDOW)
    def target(i,b):
        if i not in changed:return b
        patch=hashlib.shake_128(f'arf-change:{seed}:{i}'.encode()).digest(16384)
        return b[:8192]+patch+b[24576:]
    rows=[];pack=bytearray();base_hash=hashlib.sha256();target_hash=hashlib.sha256()
    p=zstd.ZstdCompressionParameters.from_level(LEVEL,window_log=23,enable_ldm=False,hash_log=22)
    start=time.perf_counter();cpu=time.process_time()
    for i in range(n):
        b=old(i);t=target(i,b);base_hash.update(b);target_hash.update(t)
        bh=sha(b);h=bh if i not in changed else sha(t)
        if i in changed:
            enc=zstd.ZstdCompressor(compression_params=p,dict_data=dictionary(b)).compress(t)
            assert len(enc)<WINDOW
            rows.append(['patch',h,bh,len(enc),sha(enc)]);pack.extend(enc)
        else:rows.append(['copy',h,bh,0,None])
    pin=target_hash.hexdigest()
    info={'base_release':sha(b'logical-base-release'),'base_version':1,'base_size':size,
          'base_sha256':base_hash.hexdigest(),'size':len(pack),'sha256':sha(bytes(pack)),'rows':rows}
    validate_segments(info,size,2,pin,{})
    signed=canonical({'segments':info,'size':size,'sha256':pin})
    key=Ed25519PrivateKey.generate();key.public_key().verify(key.sign(signed),signed)
    prepared=time.perf_counter()-start
    class Prior:
        pos=0
        def seek(self,off):self.pos=off
        def read(self,count):
            assert self.pos%WINDOW==0 and count==WINDOW and self.pos<size
            i=self.pos//WINDOW;self.pos+=count;b=old(i)
            return bytes([b[0]^1])+b[1:] if i==corrupt else b
    class Range:
        pack_bytes=raw_bytes=requests=0
        def range(self,path,offset,count,total,digest,endpoint):
            self.requests+=1
            if endpoint=='pack-segments':
                assert total==len(pack) and digest==info['sha256'] and offset+count<=len(pack)
                self.pack_bytes+=count
                return bytes(pack[offset:offset+count])
            assert endpoint=='artifact' and total==size and digest==pin and offset==corrupt*WINDOW and count==WINDOW
            self.raw_bytes+=count
            return target(corrupt,old(corrupt))
    class Sink:
        def __init__(self,fd):
            self.pos=self.next=0;self.parts={};self.hash=hashlib.sha256();self.max_pending=0;self.fd=fd;self.writes=0
        def seek(self,off):self.pos=off
        def write(self,b):
            assert self.pos%WINDOW==0 and len(b)==WINDOW and self.pos>=self.next and self.pos<size and self.pos not in self.parts
            assert sha(b)==rows[self.pos//WINDOW][1]
            self.parts[self.pos]=b;self.pos+=len(b);self.writes+=1
            self.max_pending=max(self.max_pending,sum(len(v) for v in self.parts.values()))
            while self.next in self.parts:
                data=self.parts.pop(self.next);self.hash.update(data);self.next+=len(data)
            return len(b)
        def flush(self):pass
        def fileno(self):return self.fd
    net=Range()
    with tempfile.TemporaryFile() as f:
        sink=Sink(f.fileno());t=time.perf_counter()
        reused,received,batches,detail=reconstruct_windows(net,'/virtual-release',info,size,pin,Prior(),sink,set())
        elapsed=time.perf_counter()-t
        assert sink.next==size and not sink.parts and sink.writes==n and sink.hash.hexdigest()==pin
        assert reused+received==size and detail['fallback_windows']==1 and detail['fallback_bytes']==WINDOW
        assert net.pack_bytes==len(pack) and net.raw_bytes==WINDOW
    return dict(boundary='LOGICAL_ALGORITHM virtual prior/ranges/sink; real window decoder, manifest segment validation and signed projection; no TLS, ACL, disk installation or durable output',
                gib=gib,seed=seed,logical_artifact_bytes=size,windows=n,patch_windows=len(changed),corrupt_copy_windows=1,
                encoded_patch_bytes=len(pack),virtual_raw_fallback_bytes=net.raw_bytes,virtual_range_body_bytes=net.pack_bytes+net.raw_bytes,
                virtual_requests=net.requests,verified_output_sha256=pin,base_sha256=info['base_sha256'],sink_pending_peak_bytes=sink.max_pending,
                peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,prepared_wall_seconds=prepared,
                reconstructed_wall_seconds=elapsed,total_process_cpu_seconds=time.process_time()-cpu,batches=batches,detail=detail,oracle='PASS')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--gib',type=int,choices=[1,2,10,50],default=10);p.add_argument('--seed',type=int,default=831239);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=run(a.gib,a.seed)
    a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
