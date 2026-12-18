"""Matched verified dictionary CPU, isolated publisher and offline external codec."""
import argparse, json, os, platform, random, resource, shutil, statistics, subprocess, tempfile, time
from pathlib import Path
import zstandard as zstd
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .chunks import BLOCK,sha,build,file_sha
from .reference import dictionary,decode_reference,_verify_dictionary,_decode_verified_reference,LEVEL
from .segments import WINDOW
from .store import publish
from .bench import invoke,measure

def alg_cases(seed):
    rng=random.Random(seed)
    b=rng.randbytes(WINDOW);yield 'random-sparse',b,b[:BLOCK]+rng.randbytes(8192)+b[BLOCK+8192:]
    b=b''.join(rng.randbytes(BLOCK//2)+bytes([i])* (BLOCK//2) for i in range(4));yield 'mixed-shift',b,b[:BLOCK]+rng.randbytes(8192)+b[BLOCK:-8192]
    b=(b'package=foo;version=1;payload=abcdefghijklmnopqrstuvwxyz\n'*100000)[:WINDOW];yield 'compressible-changed',b,b.replace(b'version=1',b'version=2',1)
    b=rng.randbytes(WINDOW//2+123);yield 'nonaligned-tail',b,b[:-99]+rng.randbytes(99)
    b=rng.randbytes(WINDOW);yield 'near-identical',b,b[:-1]+bytes([b[-1]^1])

def alg(seed):
    rows=[]
    for case,base,target in alg_cases(seed):
        frame=zstd.ZstdCompressor(compression_params=zstd.ZstdCompressionParameters.from_level(LEVEL,window_log=23,enable_ldm=False,hash_log=22),dict_data=dictionary(base)).compress(target)
        info={'base_size':len(base),'base_sha256':sha(base),'size':len(frame),'sha256':sha(frame)}
        pin=sha(target)
        assert len(frame)<len(target)
        for trial in range(7):
            order=['a8','a9'];random.Random(seed+trial).shuffle(order)
            for mode in order:
                start=time.process_time_ns();wall=time.perf_counter_ns()
                if mode=='a8':
                    assert sha(base)==info['base_sha256']
                    data=decode_reference(base,frame,info,len(target),pin)
                else:
                    proof=_verify_dictionary(base,len(base),info['base_sha256'])
                    data=_decode_verified_reference(proof,frame,info,len(target),pin)
                cpu=time.process_time_ns()-start;elapsed=time.perf_counter_ns()-wall
                assert data==target
                rows.append({'case':case,'trial':trial,'mode':mode,'cpu_ns':cpu,'wall_ns':elapsed,'base_bytes':len(base),'patch_bytes':len(frame),'target_bytes':len(target),'oracle':'PASS'})
    summaries=[]
    for case in dict.fromkeys(r['case'] for r in rows):
        x=[r for r in rows if r['case']==case]
        ratios=[next(r['cpu_ns'] for r in x if r['trial']==i and r['mode']=='a9')/next(r['cpu_ns'] for r in x if r['trial']==i and r['mode']=='a8') for i in range(7)]
        ratio=statistics.median(ratios)
        summaries.append({'case':case,'median_paired_cpu_ratio':ratio,'gate':'PASS' if ratio<=.95 else 'FAIL','ratios':ratios})
    return {'boundary':'ALG_INPROCESS parsed local immutable dictionary and same signed frame; no sockets/file I/O; process_time_ns; exact independent bytes outside timing','seed':seed,'trials':rows,'summary':summaries}

def file_pairs(root,seed,mib,pair_dir):
    rng=random.Random(seed);size=mib*BLOCK
    b=rng.randbytes(size);x=bytearray(b)
    for i in range(1,4):x[i*size//4:i*size//4+16384]=rng.randbytes(16384)
    mixed=b''.join(rng.randbytes(BLOCK//2)+bytes([i%251])*(BLOCK//2) for i in range(mib))
    shift=mixed[:size//3]+rng.randbytes(8192)+mixed[size//3:]
    source=(b'package: sample component; version: 2; signed release;\n'*(size//54+1))[:size]
    related=source.replace(b'version: 2',b'version: 1',1)
    data=[('sparse-random-update',b,bytes(x)),('shifted-mixed-update',mixed,shift),('unrelated-compressible',b,source),('related-compressible',related,source),('unrelated-random',b,rng.randbytes(size))]
    out=[]
    for name,old,new in data:
        a=root/(name+'.old');c=root/(name+'.new');a.write_bytes(old);c.write_bytes(new);out.append((name,a,c))
    if pair_dir:
        for k in ('tar','zip'):
            a=Path(pair_dir)/f'ARF-fb6f20c.{k}';c=Path(pair_dir)/f'ARF-ee56fa4.{k}'
            if a.is_file() and c.is_file():out.append(('real-arf-'+k,a,c))
    return out

def pub_child(pipe,store,source,project,version,priv,base,filtering):
    try:
        key=Ed25519PrivateKey.from_private_bytes(priv)
        info=measure(lambda:publish(store,source,project,version,key,window_base_release=base,window_prefilter=filtering))
        d=store/info['release_id'];subprocess.run(['cmp','-s',str(source),str(d/'artifact')],check=True)
        m=json.loads((d/'manifest.json').read_bytes())['signed']
        info['pack_sha256']=m.get('segments',{}).get('sha256');info['metadata_bytes']=(d/'manifest.json').stat().st_size
        info['stored_bytes']=sum(p.stat().st_size for p in d.iterdir());info['oracle']='PASS'
        pipe.send(info)
    except BaseException as e:pipe.send({'error':str(e)})
    finally:pipe.close()

def publisher(root,pairs,seed):
    rows=[]
    for case,base,target in pairs:
        store=root/(case+'-store');key=Ed25519PrivateKey.generate()
        priv=key.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption())
        prior=publish(store,base,case,1,key)
        for trial in range(3):
            order=['exhaustive','prefilter'];random.Random(seed+trial).shuffle(order)
            for mode in order:
                r=invoke(pub_child,store,target,case,2+trial,priv,prior['release_id'],mode=='prefilter',timeout=180)
                rows.append({'case':case,'trial':trial,'mode':mode,**r})
                shutil.rmtree(store/r['release_id'])
        shutil.rmtree(store)
        print('Publisher exact',case,flush=True)
    summary=[]
    for case,_,_ in pairs:
        a=[r for r in rows if r['case']==case and r['mode']=='exhaustive'];b=[r for r in rows if r['case']==case and r['mode']=='prefilter']
        ratios=[y['cpu_ns']/x['cpu_ns'] for x,y in zip(a,b)]
        retained=all(x['segment_status']==y['segment_status'] and x['segment_size']==y['segment_size'] and x['pack_sha256']==y['pack_sha256'] for x,y in zip(a,b))
        summary.append({'case':case,'median_paired_cpu_ratio':statistics.median(ratios),'median_wall_ratio':statistics.median(y['wall_ns']/x['wall_ns'] for x,y in zip(a,b)),'same_pack_or_prune':retained,'exhaustive_status':a[0]['segment_status'],'prefilter_status':b[0]['segment_status'],'exhaustive_pack_bytes':a[0]['segment_size'],'prefilter_pack_bytes':b[0]['segment_size'],'prefilter_stats':b[0]['segment_publication'],'oracle':'PASS'})
    return {'boundary':'isolated publisher process; full publication + signed manifests, cmp outside timing; 3 matched rounds','summary':summary,'trials':rows}

def run_command(args):
    before=resource.getrusage(resource.RUSAGE_CHILDREN);start=time.perf_counter_ns()
    subprocess.run(args,check=True,capture_output=True)
    after=resource.getrusage(resource.RUSAGE_CHILDREN)
    return {'wall_ns':time.perf_counter_ns()-start,'cpu_ns':round(((after.ru_utime+after.ru_stime)-(before.ru_utime+before.ru_stime))*1e9)}
def offline(root,pairs,publication):
    tool=shutil.which('zstd')
    if tool is None:return {'status':'not installed'}
    rows=[]
    for case,base,target in pairs:
        if not(case.startswith('real-') or case in ('sparse-random-update','shifted-mixed-update')):continue
        enc=root/'patch.zst';out=root/'decode';e=run_command([tool,'-q','-f','-9','-T1','--patch-from='+str(base),str(target),'-o',str(enc)])
        d=run_command([tool,'-q','-f','-d','--patch-from='+str(base),str(enc),'-o',str(out)])
        subprocess.run(['cmp','-s',str(target),str(out)],check=True)
        match=next(x for x in publication['summary'] if x['case']==case)
        rows.append({'case':case,'zstd_patch_bytes':enc.stat().st_size,'arf_segment_pack_bytes':match['prefilter_pack_bytes'],'arf_segment_status':match['prefilter_status'],'encode':e,'decode':d,'oracle':'PASS'})
        enc.unlink();out.unlink()
    return {'boundary':'OFFLINE_CODEC external zstd -9 -T1 --patch-from, no TLS/manifest/ACL/resume; not matched deployment comparison','version':subprocess.check_output([tool,'--version'],text=True).strip(),'rows':rows}

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--work-dir',type=Path,required=True);p.add_argument('--pair-dir',type=Path);p.add_argument('--seed',type=int,default=714019);p.add_argument('--mib',type=int,default=24);a=p.parse_args()
    if not 8<=a.mib<=48:p.error('bounded bench')
    build()
    report={'platform':platform.platform(),'python':platform.python_version(),'alg':alg(a.seed)}
    a.output.write_text(json.dumps(report,indent=2)+'\n')
    with tempfile.TemporaryDirectory(dir=a.work_dir,prefix='arf-verified-bench-') as tmp:
        root=Path(tmp);pairs=file_pairs(root,a.seed,a.mib,a.pair_dir)
        report['publisher']=publisher(root,pairs,a.seed);a.output.write_text(json.dumps(report,indent=2)+'\n')
        report['external']=offline(root,pairs,report['publisher']);a.output.write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
