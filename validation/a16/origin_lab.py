"""Actual loopback TLS lab: compare TLS+bearer vs mTLS+bound grant.

Matched same signed artifact/route, separate client and origin processes.
No production WAN or attack attribution. Adversarial probes only local test CA.
"""
import argparse,json,math,random,resource,shutil,statistics,subprocess,tempfile,threading,time
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from fusion_release.adaptive_bench import PacedHandler,public_bytes
from fusion_release.bench import CTX,invoke,recv,measure
from fusion_release.client import download,HTTPS
from fusion_release.chunks import build,file_sha
from fusion_release.access import new_token,token_digest
from fusion_release.metadata import key_id,canonical
from fusion_release.server import Server
from fusion_release.security_state import SecurityState,read_snapshot,verify_snapshot
from fusion_release.store import publish
from fusion_release.test_support import tls_fixture,client_tls_fixture
from fusion_release.tls_identity import certificate_pin
from fusion_release.trust import issue

def serve(pipe,root,cert,key,acl,pace,delay,client_ca,security_path):
    try:
        with Server(('127.0.0.1',0),root,None,cert,key,access_file=acl,client_ca=client_ca,security_state_path=security_path,tcp_nodelay=True) as srv:
            srv.pace_rate=pace;srv.delay=delay;srv.transport_nodelay=True;srv.RequestHandlerClass=PacedHandler
            t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
            pipe.send({'origin':f'https://localhost:{srv.server_address[1]}'})
            while True:
                cmd=pipe.recv()
                if cmd=='stop':break
                if cmd=='snapshot':pipe.send({'cpu_ns':time.process_time_ns(),'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss})
            srv.shutdown();t.join(5)
    except BaseException as exc:pipe.send({'error':str(exc)})
    finally:pipe.close()

def worker(pipe,origin,token,ca,pub,root,policy,info,out,state,mode,mbps,rtt,server_pin,cert,key):
    try:
        pipe.send(measure(lambda:download(origin,token,ca,Ed25519PublicKey.from_public_bytes(pub),info['release_id'],info['sha256'],info['project'],info['version'],out,state,quota=0,
            trust_policy=policy,root_public=Ed25519PublicKey.from_public_bytes(root),policy_generation=1,strategy=mode,link_mbps=mbps,rtt_ms=rtt,
            tls_spki_pin=server_pin,client_cert=cert,client_key=key,trace_components=True)))
    except BaseException as exc:pipe.send({'error':str(exc)})
    finally:pipe.close()

def acl_doc(token,infos,pins=None,generation=1):
    grant=dict(id='lab',token_sha256=token_digest(token),release_ids=[r['release_id'] for r in infos],expires=int(time.time())+3600,concurrency=2,requests_per_minute=60000)
    if pins is not None:grant['client_spki_sha256']=pins
    return dict(schema='arf-acl/2' if pins is not None else 'arf-acl/1',generation=generation,clients=[grant])
def write_acl(path,doc):
    temp=path.with_suffix('.next');temp.write_bytes(canonical(doc));temp.chmod(0o600);temp.replace(path)

def run_case(root,name,old,new,seed):
    d=root/name;d.mkdir();store=d/'store';pub=Ed25519PrivateKey.generate();offline=Ed25519PrivateKey.generate()
    policy=issue(offline,name,1,[key_id(pub.public_key())])
    v1=publish(store,old,name,1,pub,compress=True);v2=publish(store,new,name,2,pub,compress=True,window_base_release=v1['release_id'],min_savings_pct=1)
    modes=['auto','whole']+(['window-reference'] if v2['segment_status']=='retained' else [])
    ca,cert,key=tls_fixture(d/'tls');server_pin=certificate_pin(Path(cert).read_bytes())
    client_ca,clients=client_tls_fixture(d/'clients',['enrolled','rotated','unregistered'])
    pins={n:certificate_pin(Path(p[0]).read_bytes()) for n,p in clients.items()}
    token=new_token();rows=[];warm=[];attack=[];journals=[]
    for profile,pace,delay,mbps,rtt in [('fast',0,0,1000,0),('paced',10_000_000,.04,80,40)]:
        arms={};processes=[]
        try:
            for hardened in (False,True):
                tag='mtls' if hardened else 'legacy';acl=d/f'{profile}-{tag}.json';security_path=d/f'{profile}-{tag}.sqlite' if hardened else None
                write_acl(acl,acl_doc(token,[v1,v2],[pins['enrolled']] if hardened else None))
                a,b=CTX.Pipe();p=CTX.Process(target=serve,args=(b,store,cert,key,acl,pace,delay,client_ca if hardened else None,security_path))
                p.start();b.close();processes.append((p,a));origin=recv(a)['origin']
                arms[tag]=dict(pipe=a,origin=origin,acl=acl,security_path=security_path,client=clients['enrolled'] if hardened else (None,None))
            def fetch(tag,info,strategy,out,state):
                arm=arms[tag]
                return invoke(worker,arm['origin'],token,ca,public_bytes(pub),public_bytes(offline),policy,info,out,state,strategy,mbps,rtt,server_pin,*arm['client'],timeout=120)
            for tag,arm in arms.items():
                seed_out=d/(profile+'-'+tag+'-seed.out');seed_state=d/(profile+'-'+tag+'-seed-state')
                r=fetch(tag,v1,'whole',seed_out,seed_state);subprocess.run(['cmp','-s',str(old),str(seed_out)],check=True)
                arm['seed_state']=seed_state;warm.append(dict(profile=profile,arm=tag,exact=True,wall_ns=r['wall_ns']))
            out=d/'transfer.out';state=d/'transfer-state'
            for trial in range(2):
                schedule=[(tag,mode) for tag in arms for mode in modes];random.Random(seed+trial).shuffle(schedule)
                for tag,mode in schedule:
                    arm=arms[tag];shutil.copyfile(old,out);shutil.rmtree(state,ignore_errors=True);shutil.copytree(arm['seed_state'],state)
                    arm['pipe'].send('snapshot');before=recv(arm['pipe'])
                    r=fetch(tag,v2,mode,out,state)
                    arm['pipe'].send('snapshot');after=recv(arm['pipe'])
                    subprocess.run(['cmp','-s',str(new),str(out)],check=True)
                    rows.append(dict(profile=profile,trial=trial,arm=tag,strategy=mode,oracle='PASS',layout=r['layout'],wall_ns=r['wall_ns'],cpu_ns=r['cpu_ns'],server_cpu_ns=after['cpu_ns']-before['cpu_ns'],http_body_bytes=r['http_body_bytes'],requests=r['requests'],decision=r.get('decision',{})))
            # Local-only real attack boundary matrix AFTER timed matched transfers.
            arm=arms['mtls'];old_net=HTTPS(arm['origin'],token,ca,tls_spki_pin=server_pin,client_cert=clients['enrolled'][0],client_key=clients['enrolled'][1])
            def req(label,who,credential=token,expect=200,net=None,release_id=None):
                own=net or HTTPS(arm['origin'],credential,ca,tls_spki_pin=server_pin,client_cert=clients[who][0],client_key=clients[who][1])
                try:
                    response=own.request('/v1/releases/'+(release_id or v2['release_id'])+'/manifest');body=response.read()
                    attack.append(dict(profile=profile,case=label,expected=expect,observed=response.status,body_bytes=len(body)))
                    assert response.status==expect and (expect==200 or not body)
                finally:
                    if net is None:own.close()
            try:
                req('enrolled-control','enrolled',net=old_net);req('valid-ca-wrong-leaf-stolen-token','unregistered',expect=401)
                req('wrong-token-enrolled','enrolled',credential=new_token(),expect=401)
                req('out-of-scope','enrolled',expect=404,release_id='f'*64)
                write_acl(arm['acl'],acl_doc(token,[v1,v2],[pins['enrolled'],pins['rotated']],2))
                req('rotation-overlap','rotated');req('overlap-old-connection','enrolled',net=old_net)
                write_acl(arm['acl'],acl_doc(token,[v1,v2],[pins['rotated']],3))
                req('revoked-old-connection','enrolled',net=old_net,expect=401);req('new-key-control','rotated')
                write_acl(arm['acl'],acl_doc(token,[v1,v2],[pins['enrolled'],pins['rotated']],2))
                req('acl-rollback','rotated',expect=503)
                write_acl(arm['acl'],acl_doc(token,[v1,v2],[pins['rotated']],4))
                req('higher-generation-recovery','rotated')
            finally:old_net.close()
            journal=read_snapshot(arm['security_path']);assert verify_snapshot(journal);journals.append(dict(profile=profile,snapshot=journal))
            print(name,profile,'exact',sum(r['profile']==profile for r in rows),'admission checks',len([r for r in attack if r['profile']==profile]),flush=True)
        finally:
            for p,a in processes:
                try:
                    if p.is_alive():a.send('stop');p.join(10)
                finally:
                    if p.is_alive():p.kill();p.join()
                    a.close()
    return dict(case=name,old_sha256=file_sha(old),target_sha256=file_sha(new),size=v2['size'],rows=rows,warm=warm,admission=attack,journals=journals)

def journal_bench(root,n=200):
    times=[]
    with_dummy=SecurityState(root/'journal.sqlite',64)
    try:
        with_dummy.accept_policy(1,'a'*64)
        for _ in range(n):
            start=time.perf_counter_ns();with_dummy.record('AUTH_DENIED');times.append(time.perf_counter_ns()-start)
        s=with_dummy.snapshot();assert verify_snapshot(s);assert len(s['events'])==64 and s['head']['sequence']==n+1
        return dict(writes=n,retained=len(s['events']),head_sequence=s['head']['sequence'],median_ms=statistics.median(times)/1e6,p95_ms=sorted(times)[math.ceil(.95*n)-1]/1e6)
    finally:with_dummy.close()

def summary(cases):
    pairs=[];attack=[]
    for c in cases:
        rr={(r['profile'],r['trial'],r['strategy'],r['arm']):r for r in c['rows']}
        for (profile,trial,mode,arm),r in rr.items():
            if arm!='mtls':continue
            a=rr[(profile,trial,mode,'legacy')];assert r['layout']==a['layout'] and r['http_body_bytes']==a['http_body_bytes'] and r['requests']==a['requests']
            pairs.append(dict(case=c['case'],profile=profile,trial=trial,strategy=mode,wall_delta_ms=(r['wall_ns']-a['wall_ns'])/1e6,
                wall_ratio=r['wall_ns']/a['wall_ns'],cpu_delta_ms=(r['cpu_ns']-a['cpu_ns'])/1e6,server_cpu_delta_ms=(r['server_cpu_ns']-a['server_cpu_ns'])/1e6))
        attack+=c['admission']
    assert all(x['observed']==x['expected'] for x in attack)
    return dict(exact=sum(len(c['rows']) for c in cases),warm_seeds=sum(len(c['warm']) for c in cases),paired=len(pairs),identical_body_and_requests=len(pairs),
        admission_checks=len(attack),denial_checks=sum(x['expected']!=200 for x in attack),matched_denials=sum(x['expected']!=200 and x['observed']==x['expected'] and x['body_bytes']==0 for x in attack),
        median_wall_delta_ms=statistics.median(x['wall_delta_ms'] for x in pairs),median_wall_ratio=statistics.median(x['wall_ratio'] for x in pairs),
        median_server_cpu_delta_ms=statistics.median(x['server_cpu_delta_ms'] for x in pairs),pairs=pairs)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--pair-dir',required=True,type=Path);p.add_argument('--output',required=True,type=Path);p.add_argument('--seed',type=int,default=99001);a=p.parse_args();build()
    with tempfile.TemporaryDirectory(prefix='arf-origin-lab-') as tmp:
        root=Path(tmp);rng=random.Random(a.seed);old=root/'synthetic-old';new=root/'synthetic-new'
        data=rng.randbytes(8*1024**2);old.write_bytes(data);changed=bytearray(data);changed[5*1024**2:5*1024**2+65536]=rng.randbytes(65536);new.write_bytes(changed)
        pairs=[('synthetic-sparse',old,new)]+[(f'real-arf-{k}',a.pair_dir/f'ARF-fb6f20c.{k}',a.pair_dir/f'ARF-ee56fa4.{k}') for k in ('zip','tar')]
        report=dict(boundary='Separate processes, actual local TLS, independent cmp, application paced not WAN; local authorized adversarial fixture only',seed=a.seed,cases=[])
        for name,o,n in pairs:report['cases'].append(run_case(root,name,o,n,a.seed));a.output.write_text(json.dumps(report,indent=2)+'\n')
        report['summary']=summary(report['cases']);report['journal_benchmark']=journal_bench(root);a.output.write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({k:v for k,v in report['summary'].items() if k!='pairs'},indent=2));print('journal',report['journal_benchmark'])
