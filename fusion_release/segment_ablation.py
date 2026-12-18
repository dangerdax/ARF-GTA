"""Bounded hash-table ablation: independent random windows, exact target hash."""
import argparse
import json
from pathlib import Path
import random
import resource
import time
import zstandard as zstd
from .bench import CTX,invoke
from .chunks import MAX,sha
from .reference import dictionary,decode_reference

def worker(pipe,table,seed):
    try:
        rng=random.Random(seed);base=rng.randbytes(MAX);target=rng.randbytes(16384)+base[16384:]
        options={} if table is None else {'hash_log':table}
        params=zstd.ZstdCompressionParameters.from_level(9,window_log=23,enable_ldm=False,**options)
        t=time.process_time_ns();encoded=zstd.ZstdCompressor(compression_params=params,dict_data=dictionary(base)).compress(target);cpu=time.process_time_ns()-t
        proof={'base_size':len(base),'base_sha256':sha(base),'size':len(encoded),'sha256':sha(encoded)}
        assert decode_reference(base,encoded,proof,len(target),sha(target))==target
        pipe.send({'hash_log':params.hash_log,'seed':seed,'encoded_bytes':len(encoded),'encode_cpu_ns':cpu,'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'oracle':'PASS'})
    except BaseException as e:pipe.send({'error':str(e)})
    finally:pipe.close()
def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    rows=[invoke(worker,table,seed) for seed in (538911,93715,980101) for table in (None,22,23)]
    a.output.write_text(json.dumps(rows,indent=2)+'\n')
if __name__=='__main__':main()
