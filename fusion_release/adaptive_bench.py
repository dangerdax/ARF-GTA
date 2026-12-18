"""Matched signed HTTPS experiment: conventional forced modes vs selector.

All arms share immutable release metadata, token ACL, root policy, TLS origin,
and prior artifact. Optional application-write pacing and per-request delay
are not kernel WAN emulation. Independent cmp is outside measured client time.
"""
import argparse
import json
import multiprocessing as mp
import os
from pathlib import Path
import platform
import random
import resource
import shutil
import socket
import statistics
import subprocess
import tempfile
import threading
import time
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from .access import new_token,token_digest
from .bench import invoke,measure,recv,CTX
from .chunks import BLOCK,build,file_sha
from .client import download
from .metadata import canonical,key_id
from .policy import STRATEGIES
from .server import Server,Handler
from .store import publish
from .test_support import tls_fixture
from .trust import issue

class PacedWriter:
    def __init__(self,wrapped,bytes_per_second):self.wrapped=wrapped;self.rate=bytes_per_second
    def write(self,data):
        if self.rate:time.sleep(len(data)/self.rate)
        return self.wrapped.write(data)
    def __getattr__(self,name):return getattr(self.wrapped,name)

class PacedHandler(Handler):
    def setup(self):
        super().setup()
        if self.server.transport_nodelay is not None:
            self.request.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,int(self.server.transport_nodelay))
        self.wfile=PacedWriter(self.wfile,self.server.pace_rate)
    def serve_release(self,release_id,kind):
        if self.server.delay:time.sleep(self.server.delay)
        return super().serve_release(release_id,kind)

def serve(pipe,root,cert,key,acl,pace,delay,tcp_nodelay=None):
    try:
        with Server(('127.0.0.1',0),root,None,cert,key,access_file=acl) as server:
            server.pace_rate=pace;server.delay=delay;server.transport_nodelay=tcp_nodelay;server.RequestHandlerClass=PacedHandler
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            pipe.send({'origin':f'https://localhost:{server.server_address[1]}'})
            while True:
                cmd=pipe.recv()
                if cmd=='stop':break
                if isinstance(cmd,tuple) and cmd[0]=='shape':
                    server.pace_rate=cmd[1];server.delay=cmd[2];pipe.send({'shape':'ready'})
                elif cmd=='snapshot':pipe.send({'cpu_ns':time.process_time_ns(),'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss})
                else:raise ValueError('unknown benchmark command')
            server.shutdown();thread.join(5)
    except BaseException as exc:pipe.send({'error':str(exc)})
    finally:pipe.close()

def worker(pipe,origin,token,ca,pub,rootpub,policy,info,out,state,mode,mbps,rtt):
    try:
        pub=Ed25519PublicKey.from_public_bytes(pub);rootpub=Ed25519PublicKey.from_public_bytes(rootpub)
        r=measure(lambda:download(origin,token,ca,pub,info['release_id'],info['sha256'],info['project'],info['version'],out,state,
             quota=0,trust_policy=policy,root_public=rootpub,policy_generation=1,strategy='auto' if mode in ('auto-learn','auto-v4','auto-no-reference','auto-learn-no-reference','auto-a8') else 'window-reference' if mode=='window-reference-a8' else 'whole' if mode=='seed-learn' else mode,link_mbps=mbps,rtt_ms=rtt,learn=mode in ('auto-learn','auto-v4','seed-learn','auto-learn-no-reference'),guard_profile=mode!='auto-v4',allow_reference=mode not in ('auto-no-reference','auto-learn-no-reference'),window_optimization=mode not in ('auto-a8','window-reference-a8'),trace_components=True))
        pipe.send(r)
    except BaseException as exc:pipe.send({'error':str(exc)})
    finally:pipe.close()

def public_bytes(k):return k.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)

def cases(root,seed,mib,pair_dir,include_repeated=False):
    rng=random.Random(seed);size=mib*BLOCK
    random_bytes=rng.randbytes(size)
    changed=bytearray(random_bytes)
    for i in range(1,4):
        off=i*size//4;changed[off:off+16384]=rng.randbytes(16384)
    mixed=b''.join(rng.randbytes(BLOCK//2)+bytes([i%251])*(BLOCK//2) for i in range(mib))
    shift=mixed[:size//3]+rng.randbytes(8192)+mixed[size//3:]
    source=(b'package: sample component; version: 2; signed release;\n'*(size//54+1))[:size]
    rows=[('cold-compressible',None,source),('cold-incompressible',None,random_bytes),
          ('sparse-random-update',random_bytes,bytes(changed)),('shifted-mixed-update',mixed,shift),
          ('unrelated-compressible',random_bytes,source)]
    if include_repeated:rows.append(('cold-repeated-binary',None,random_bytes*3))
    output=[]
    for name,old,new in rows:
        prev=None
        if old is not None:prev=root/(name+'.old');prev.write_bytes(old)
        cur=root/(name+'.new');cur.write_bytes(new);output.append((name,prev,cur))
    if pair_dir:
        for kind in ('zip','tar'):
            old=Path(pair_dir)/f'ARF-fb6f20c.{kind}';new=Path(pair_dir)/f'ARF-ee56fa4.{kind}'
            if not old.is_file() or not new.is_file():raise FileNotFoundError('benchmark release pair missing')
            output.append(('real-arf-'+kind,old,new))
    return output

def train_shape(profile,pace,delay):
    if profile.startswith(('changed-fast-to-paced','changed-bandwidth-only')):return (0,0)
    if profile.startswith('changed-paced-to-fast'):return (3125000,.06)
    return pace,delay

def execute(root,case,previous,current,profiles,rounds,seed,warm_prior=False,min_savings_pct=1,learn_trials=False,guard_trials=False,selector_only=False,reference_trials=False,segment_trials=False,window_trials=False,verified_trials=False):
    directory=root/case;directory.mkdir();store=directory/'store'
    key=Ed25519PrivateKey.generate();offline=Ed25519PrivateKey.generate()
    policy=issue(offline,case,1,[key_id(key.public_key())])
    seed_info=measure(lambda:publish(store,previous,case,1,key)) if warm_prior and previous else None
    info=measure(lambda:publish(store,current,case,2 if seed_info else 1,key,compress=True,min_savings_pct=min_savings_pct,reference_base=previous if reference_trials else None,segment_base_release=seed_info['release_id'] if segment_trials and not window_trials and seed_info else None,window_base_release=seed_info['release_id'] if window_trials and seed_info else None))
    conventional_pub=None
    if reference_trials or segment_trials:
        conventional_pub=measure(lambda:publish(directory/'conventional-store',current,case,2 if seed_info else 1,key,compress=True,min_savings_pct=min_savings_pct))
        conventional_dir=directory/'conventional-store'/conventional_pub['release_id']
        conventional_pub['stored_logical_bytes']=sum(p.stat().st_size for p in conventional_dir.iterdir() if p.is_file())
        conventional_pub['stored_allocated_bytes']=sum(p.stat().st_blocks*512 for p in conventional_dir.iterdir() if p.is_file())
        conventional_pub['metadata_bytes']=(conventional_dir/'manifest.json').stat().st_size
    pubdir=store/info['release_id']
    info['stored_logical_bytes']=sum(p.stat().st_size for p in pubdir.iterdir() if p.is_file())
    info['stored_allocated_bytes']=sum(p.stat().st_blocks*512 for p in pubdir.iterdir() if p.is_file())
    info['metadata_bytes']=(pubdir/'manifest.json').stat().st_size
    token=new_token();acl=directory/'acl.json'
    acl.write_bytes(canonical({'schema':'arf-acl/1','generation':1,'clients':[{'id':'bench','token_sha256':token_digest(token),'release_ids':[info['release_id']]+([seed_info['release_id']] if seed_info else []),
              'expires':int(time.time())+3600,'concurrency':1,'requests_per_minute':60000}]}));acl.chmod(0o600)
    ca,cert,tlskey=tls_fixture(directory/'tls')
    modes=['auto','whole','fixed','cdc']
    modes+= [name+'-zstd' for name in ('whole','fixed','cdc') if name in info['encoded_sizes']]
    if previous is None:modes=[m for m in modes if m in ('auto','whole','whole-zstd','fixed','cdc','fixed-zstd','cdc-zstd')]
    if reference_trials:
        modes.insert(1,'auto-no-reference')
        if info.get('reference_status')=='retained':modes.append('reference-zstd')
    if segment_trials:
        modes.insert(1,'auto-no-reference')
        if info.get('segment_status')=='retained':
            modes.append('segmented-reference')
            if window_trials:modes.append('window-reference')
    if verified_trials:
        modes.insert(1,'auto-a8')
        if 'window-reference' in modes:modes.append('window-reference-a8')
    if learn_trials:modes.insert(1,'auto-learn')
    if learn_trials and reference_trials:modes.insert(2,'auto-learn-no-reference')
    if guard_trials:modes.insert(2,'auto-v4')
    if selector_only:modes=[m for m in modes if m.startswith('auto')]
    rows=[];warm_seeds=[]
    for profile,pace,delay,mbps,rtt in profiles:
        training_pace,training_delay=train_shape(profile,pace,delay)
        a,b=CTX.Pipe();server=CTX.Process(target=serve,args=(b,store,cert,tlskey,acl,training_pace,training_delay,True if profile.endswith("-nodelay") else False if profile.endswith("-nagle") else None));server.start();b.close()
        try:
            origin=recv(a)['origin']
            prior_state=directory/'seed-state'
            if seed_info:
                out=directory/'transfer.out';out.unlink(missing_ok=True)
                state=directory/'client-state';shutil.rmtree(state,ignore_errors=True);shutil.rmtree(prior_state,ignore_errors=True)
                seed_stats=invoke(worker,origin,token,ca,public_bytes(key),public_bytes(offline),policy,seed_info,out,state,'seed-learn' if learn_trials else 'whole',mbps,rtt,timeout=120)
                subprocess.run(['cmp','-s',str(previous),str(out)],check=True)
                shutil.copytree(state,prior_state)
                warm_seeds.append({'profile':profile,'oracle':'PASS',**seed_stats})
            if (training_pace,training_delay)!=(pace,delay):
                a.send(('shape',pace,delay));assert recv(a)['shape']=='ready'
            for trial in range(rounds):
                order=list(modes);random.Random(seed+trial).shuffle(order)
                for mode in order:
                    out=directory/'transfer.out';out.unlink(missing_ok=True)
                    state=directory/'client-state';shutil.rmtree(state,ignore_errors=True)
                    if previous is not None:shutil.copyfile(previous,out)
                    if seed_info:shutil.copytree(prior_state,state)
                    a.send('snapshot');before=recv(a)
                    r=invoke(worker,origin,token,ca,public_bytes(key),public_bytes(offline),policy,info,out,state,mode,mbps,rtt,timeout=120)
                    a.send('snapshot');after=recv(a)
                    subprocess.run(['cmp','-s',str(current),str(out)],check=True)
                    rows.append({'profile':profile,'trial':trial,'forced_strategy':mode,'server_cpu_ns':after['cpu_ns']-before['cpu_ns'],
                                 'server_peak_rss_kib':after['peak_rss_kib'],'oracle':'PASS',**r})
            print(case,profile,'passed',len([r for r in rows if r['profile']==profile]),flush=True)
            a.send('stop');server.join(10)
        finally:
            if server.is_alive():server.kill();server.join()
            a.close()
    summaries={}
    for profile,*_ in profiles:
        summaries[profile]={}
        for mode in modes:
            rr=[r for r in rows if r['profile']==profile and r['forced_strategy']==mode]
            summaries[profile][mode]={**{f'median_{field}':statistics.median(r[field] for r in rr) for field in ('wall_ns','cpu_ns','server_cpu_ns','http_body_bytes','requests','peak_rss_kib')},
                                      'selected':[r['layout'] for r in rr]}
    return {'case':case,'previous_sha256':file_sha(previous) if previous else None,'artifact_sha256':file_sha(current),'publication':info,'verified':len(rows),
       'summary':summaries,'trials':rows,'warm_seed_publication':seed_info,'warm_seed_downloads':warm_seeds,'conventional_publication':conventional_pub}

def main():
    p=argparse.ArgumentParser();p.add_argument('--mib',type=int,default=4);p.add_argument('--rounds',type=int,default=2);p.add_argument('--seed',type=int,default=62831)
    p.add_argument('--pair-dir');p.add_argument('--output',required=True,type=Path);p.add_argument('--only',nargs='+');p.add_argument('--fast-only',action='store_true');p.add_argument('--warm-prior',action='store_true');p.add_argument('--pack-savings-pct',type=int,default=1);p.add_argument('--include-repeated',action='store_true');p.add_argument('--learn-trials',action='store_true',help='compare fixed 100/20 priors to passive learning on previous verified release');p.add_argument('--changed-link-only',action='store_true',help='train on fast loopback, then slow the same origin before matched trials');p.add_argument('--guard-trials',action='store_true',help='include unguarded v4 policy control');p.add_argument('--transition-suite',action='store_true',help='combined, bandwidth-only and reverse changes');p.add_argument('--selector-only',action='store_true',help='matched selector arms only for holdout');p.add_argument('--reference-trials',action='store_true',help='publish conditional reference and compare same-release no-reference and forced paths');p.add_argument('--latency-ablation',action='store_true',help='experimental matched server TCP_NODELAY on/off fast loopback')
    p.add_argument('--segment-trials',action='store_true',help='matched segmented reference trial including fast known/unknown priors')
    p.add_argument('--window-trials',action='store_true',help='release/5 window vs strict reference and conventional arms')
    p.add_argument('--verified-trials',action='store_true',help='release/5 with matched a8 client control')
    a=p.parse_args()
    if a.verified_trials:a.window_trials=True
    if a.window_trials:a.segment_trials=True
    if not 2<=a.mib<=(64 if a.segment_trials else 16) or not 1<=a.rounds<=7 or not 1<=a.pack_savings_pct<=90:p.error('bounded test')
    build()
    profiles=[('fast-loopback',0,0,1000,0)]
    if not a.fast_only:profiles.append(('paced-80Mbps-40ms',10_000_000,.04,80,40))
    if a.segment_trials:
        if not a.warm_prior or a.reference_trials:p.error('segmented trials require warm prior and no release/3 trials')
        profiles=[('fast-loopback-known-nodelay',0,0,1000,0),('fast-loopback-unknown-nodelay',0,0,100,20),('paced-80Mbps-40ms-nodelay',10000000,.04,80,40)]
    if a.reference_trials:
        if not a.warm_prior:p.error('reference trial needs --warm-prior')
        profiles=[('fast-loopback-unknown',0,0,100,20),('paced-25Mbps-60ms-unknown',3125000,.06,100,20)]
    if a.learn_trials:
        if not a.warm_prior:p.error('learning trial needs --warm-prior')
        profiles=[('fast-loopback-unknown',0,0,100,20),('paced-25Mbps-60ms-unknown',3125000,.06,100,20)]
    if (a.guard_trials or a.transition_suite) and not a.learn_trials:p.error('control trials need --learn-trials')
    if a.selector_only and not (a.learn_trials or a.reference_trials):p.error('selector-only needs learning or references')
    if a.latency_ablation:
        if not a.reference_trials:p.error('latency ablation requires --reference-trials')
        profiles=[('fast-loopback-nagle',0,0,100,20),('fast-loopback-nodelay',0,0,100,20)]
    if a.changed_link_only:
        if not a.learn_trials:p.error('changed link requires --learn-trials')
        profiles=[('changed-fast-to-paced-25Mbps-60ms',3125000,.06,100,20)]
    if a.transition_suite:
        profiles=[('changed-fast-to-paced-25Mbps-60ms',3125000,.06,100,20),('changed-bandwidth-only-25Mbps',3125000,0,100,20),('changed-paced-to-fast',0,0,100,20)]
    report={'boundary':'separate Linux publisher/client and HTTPS service processes, actual TLS; per-response app write pacing not WAN; exact cmp independent outside timing',
      'security':'same root policy, scoped ACL, release manifest and exact output hash per case; all forced baselines share publication metadata',
      'platform':platform.platform(),'python':platform.python_version(),'seed':a.seed,'rounds':a.rounds,'size_mib':a.mib,'warm_prior':a.warm_prior,'learn_trials':a.learn_trials,'guard_trials':a.guard_trials,'reference_trials':a.reference_trials,'segment_trials':a.segment_trials,'window_trials':a.window_trials,'verified_trials':a.verified_trials,'latency_ablation':a.latency_ablation,'selector_only':a.selector_only,'min_pack_savings_pct':a.pack_savings_pct,
      'profiles':[{'name':p,'pace_bytes_per_second':rate,'delay_per_request_s':d,'training_pace_bytes_per_second':train_shape(p,rate,d)[0],'training_delay_s':train_shape(p,rate,d)[1],'link_mbps_prior':m,'rtt_ms_prior':r,'server_tcp_nodelay':True if p.endswith('-nodelay') else False if p.endswith('-nagle') else None} for p,rate,d,m,r in profiles],'cases':[]}
    with tempfile.TemporaryDirectory(prefix='arf-adaptive-') as td:
        root=Path(td)
        for case,old,new in cases(root,a.seed,a.mib,a.pair_dir,a.include_repeated):
            if a.only and case not in a.only:continue
            report['cases'].append(execute(root,case,old,new,profiles,a.rounds,a.seed,a.warm_prior,a.pack_savings_pct,a.learn_trials,a.guard_trials,a.selector_only,a.reference_trials,a.segment_trials,a.window_trials,a.verified_trials))
            a.output.write_text(json.dumps(report,indent=2)+'\n')
    print('Total exact verified trials:',sum(c['verified'] for c in report['cases']),flush=True)
if __name__=='__main__':main()
