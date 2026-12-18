"""Publisher reference hash-table sizing ablation; no network/CPU deployment claim."""
import argparse
import json
from pathlib import Path
import random
import resource
import time
import zstandard as zstd
from fusion_release.bench import CTX,invoke
from fusion_release.chunks import BLOCK,sha

def worker(pipe,mib,seed,tuned):
    try:
        r=random.Random(seed);size=mib*BLOCK;base=r.randbytes(size);target=bytearray(base)
        for i in (1,2,3):
            off=i*size//4;target[off:off+16384]=r.randbytes(16384)
        dictionary=zstd.ZstdCompressionDict(base,dict_type=zstd.DICT_TYPE_RAWCONTENT)
        params=zstd.ZstdCompressionParameters.from_level(9,window_log=23,enable_ldm=False,**({'hash_log':23} if tuned else {}))
        start=time.process_time_ns();wall=time.perf_counter_ns()
        patch=zstd.ZstdCompressor(compression_params=params,dict_data=dictionary).compress(target)
        cpu=time.process_time_ns()-start;wall=time.perf_counter_ns()-wall
        out=zstd.ZstdDecompressor(dict_data=dictionary).decompress(patch,max_output_size=size,allow_extra_data=False)
        if out!=target:raise AssertionError('reference encoder output mismatch')
        pipe.send({'tuned':tuned,'hash_log':params.hash_log,'chain_log':params.chain_log,'patch_bytes':len(patch),'base_sha256':sha(base),'target_sha256':sha(target),
                   'cpu_ns':cpu,'wall_ns':wall,'process_peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'oracle':'PASS'})
    except BaseException as exc:pipe.send({'error':str(exc)})
    finally:pipe.close()
def main():
    p=argparse.ArgumentParser();p.add_argument('--mib',type=int,default=6);p.add_argument('--seed',type=int,default=73991);p.add_argument('--rounds',type=int,default=3);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if not 5<=a.mib<=8 or not 1<=a.rounds<=5:p.error('bounded test')
    rows=[]
    for i in range(a.rounds):
        order=[False,True];random.Random(a.seed+i).shuffle(order)
        for tuned in order:rows.append({'trial':i,**invoke(worker,a.mib,a.seed,tuned)})
    a.output.write_text(json.dumps({'boundary':'OFFLINE_PUBLISHER_CODEC: separate processes, same artifact, Zstd compression only timed; exact roundtrip; peak RSS includes fixture and Python','seed':a.seed,'mib':a.mib,'trials':rows},indent=2)+'\n')
if __name__=='__main__':main()
