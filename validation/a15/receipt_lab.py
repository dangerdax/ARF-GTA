"""Matched receipt-on/off real TLS lab; independent cmp; no live routing override."""
import argparse,json,random,shutil,statistics,tempfile,time
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from fusion_release.adaptive_bench import serve,public_bytes
from fusion_release.bench import measure,invoke,recv,CTX
from fusion_release.client import download
from fusion_release.chunks import build,file_sha
from fusion_release.access import new_token,token_digest
from fusion_release.metadata import canonical,key_id,digest,IntegrityError
from fusion_release.receipts import ReceiptLedger,ReceiptLearner,pins,verify_receipt
from fusion_release.store import publish
from fusion_release.test_support import tls_fixture
from fusion_release.trust import issue,verify_policy
from fusion_release.tls_identity import certificate_pin
import subprocess

def worker(pipe,origin,token,ca,pub,root,policy,info,out,state,strategy,mbps,rtt,challenge,receiver,verifier,tls_pin):
    try:
        kwargs={} if challenge is None else dict(receipt_challenge=challenge,receipt_key=Ed25519PrivateKey.from_private_bytes(receiver),receipt_verifier_public=Ed25519PublicKey.from_public_bytes(verifier))
        result=measure(lambda:download(origin,token,ca,Ed25519PublicKey.from_public_bytes(pub),info['release_id'],info['sha256'],info['project'],info['version'],out,state,quota=0,
            trust_policy=policy,root_public=Ed25519PublicKey.from_public_bytes(root),policy_generation=1,strategy=strategy,link_mbps=mbps,rtt_ms=rtt,trace_components=True,tls_spki_pin=tls_pin,**kwargs))
        pipe.send(result)
    except BaseException as exc:pipe.send({'error':str(exc)})
    finally:pipe.close()

def run_case(root,name,old,new,rounds,seed):
    d=root/name;d.mkdir();store=d/'store';publisher=Ed25519PrivateKey.generate();offline=Ed25519PrivateKey.generate();receiver=Ed25519PrivateKey.generate();verifier=Ed25519PrivateKey.generate()
    receiver_raw=receiver.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption())
    policy=issue(offline,name,1,[key_id(publisher.public_key())]);trust=verify_policy(policy,offline.public_key(),name,1)
    v1=publish(store,old,name,1,publisher,compress=True)
    v2=publish(store,new,name,2,publisher,compress=True,window_base_release=v1['release_id'],min_savings_pct=1)
    modes=['auto','whole']+(['window-reference'] if v2['segment_status']=='retained' else [])
    token=new_token();acl=d/'acl.json';acl.write_bytes(canonical({'schema':'arf-acl/1','generation':1,'clients':[{'id':'lab','token_sha256':token_digest(token),'release_ids':[v1['release_id'],v2['release_id']],
        'expires':int(time.time())+3600,'concurrency':1,'requests_per_minute':60000}]}));acl.chmod(0o600)
    ca,cert,tls_key=tls_fixture(d/'tls');tls_pin=certificate_pin(Path(cert).read_bytes());rows=[];warm=[];replays=0;learner_count=0;audience=digest(('receipt-lab-'+name).encode())
    with ReceiptLedger(d/'verifier.sqlite',verifier.public_key()) as ledger:
        learner=ReceiptLearner(ledger)
        for profile,pace,delay,mbps,rtt in [('fast',0,0,1000,0),('paced',10_000_000,.04,80,40)]:
            a,b=CTX.Pipe();server=CTX.Process(target=serve,args=(b,store,cert,tls_key,acl,pace,delay,True));server.start();b.close()
            try:
                origin=recv(a)['origin'];out=d/'out';state=d/'state';seed_state=d/'seed-state'
                for p in (state,seed_state):shutil.rmtree(p,ignore_errors=True)
                out.unlink(missing_ok=True)
                def fetch(info,strategy,challenge=None):
                    return invoke(worker,origin,token,ca,public_bytes(publisher),public_bytes(offline),policy,info,out,state,strategy,mbps,rtt,challenge,receiver_raw,public_bytes(verifier),tls_pin,timeout=120)
                copied=fetch(v1,'whole');subprocess.run(['cmp','-s',str(old),str(out)],check=True)
                shutil.copytree(state,seed_state);warm.append({'profile':profile,'oracle':'PASS','wall_ns':copied['wall_ns']})
                for trial in range(rounds):
                    combinations=[(mode,on) for mode in modes for on in (False,True)]
                    random.Random(seed+trial).shuffle(combinations)
                    for mode,on in combinations:
                        shutil.copyfile(old,out);shutil.rmtree(state);shutil.copytree(seed_state,state)
                        c=ledger.issue(pins(origin,trust,publisher.public_key(),receiver.public_key(),audience,v2['release_id'],v2['sha256'],name,2,v2['size'],tls_pin,mode),verifier) if on else None
                        result=fetch(v2,mode,c);subprocess.run(['cmp','-s',str(new),str(out)],check=True)
                        r=dict(profile=profile,trial=trial,requested=mode,enabled=on,oracle='PASS',layout=result['layout'],wall_ns=result['wall_ns'],
                            cpu_ns=result['cpu_ns'],http_body_bytes=result['http_body_bytes'],requests=result['requests'])
                        if on:
                            assert result['receipt_status']=='signed'
                            raw=canonical(result['receipt']);started=time.perf_counter_ns()
                            learned=learner.ingest(raw,receiver.public_key());verifier_ns=time.perf_counter_ns()-started
                            learner_count+=int(learned)
                            b=verify_receipt(raw,receiver.public_key(),verifier.public_key())
                            assert b['challenge']==c and b['observed']==result['layout'] and b['http_body_bytes']==result['http_body_bytes']
                            try:ledger.accept(raw,receiver.public_key())
                            except IntegrityError:replays+=1
                            else:raise AssertionError('replay accepted')
                            r.update(receipt=result['receipt'],receipt_bytes=len(raw),receipt_sha256=digest(raw),verify_ingest_ns=verifier_ns,learned=learned)
                        else:assert 'receipt' not in result
                        rows.append(r)
                print(name,profile,'exact',sum(r['profile']==profile for r in rows),flush=True)
                a.send('stop');server.join(10)
            finally:
                if server.is_alive():server.kill();server.join()
                a.close()
        return dict(case=name,old_sha256=file_sha(old),new_sha256=file_sha(new),size=v2['size'],receiver_public=public_bytes(receiver).hex(),verifier_public=public_bytes(verifier).hex(),
            exact=len(rows),warm=warm,replay_denials=replays,learning_observations=learner_count,model_entries=learner.twin.entries,rows=rows)

def summary(cases):
    paired=[];onrows=[]
    for c in cases:
        rr={(r['profile'],r['trial'],r['requested'],r['enabled']):r for r in c['rows']}
        for (profile,trial,mode,on),r in rr.items():
            if not on:continue
            a=rr[(profile,trial,mode,False)];assert r['layout']==a['layout'] and r['http_body_bytes']==a['http_body_bytes'] and r['requests']==a['requests']
            paired.append(dict(case=c['case'],profile=profile,trial=trial,strategy=mode,wall_delta_ms=(r['wall_ns']-a['wall_ns'])/1e6,
                wall_ratio=r['wall_ns']/a['wall_ns'],cpu_delta_ms=(r['cpu_ns']-a['cpu_ns'])/1e6));onrows.append(r)
    return dict(exact=sum(c['exact'] for c in cases),warm_seeds=sum(len(c['warm']) for c in cases),receipts=len(onrows),
        replay_denied=sum(c['replay_denials'] for c in cases),learning_observations=sum(c['learning_observations'] for c in cases),
        receipt_bytes_min=min(r['receipt_bytes'] for r in onrows),receipt_bytes_max=max(r['receipt_bytes'] for r in onrows),
        receipt_bytes_median=statistics.median(r['receipt_bytes'] for r in onrows),median_verifier_ingest_ms=statistics.median(r['verify_ingest_ns'] for r in onrows)/1e6,
        median_wall_delta_ms=statistics.median(r['wall_delta_ms'] for r in paired),median_wall_ratio=statistics.median(r['wall_ratio'] for r in paired),
        median_cpu_delta_ms=statistics.median(r['cpu_delta_ms'] for r in paired),paired=paired)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--pair-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--seed',type=int,default=98201);a=p.parse_args();build()
    with tempfile.TemporaryDirectory(prefix='arf-receipt-lab-') as tmp:
        root=Path(tmp);rng=random.Random(a.seed);old=root/'synthetic-old';new=root/'synthetic-new'
        data=rng.randbytes(8*1024**2);old.write_bytes(data);changed=bytearray(data);changed[5*1024**2:5*1024**2+65536]=rng.randbytes(65536);new.write_bytes(changed)
        pairs=[('synthetic-sparse',old,new)]+[('real-arf-'+k,a.pair_dir/f'ARF-fb6f20c.{k}',a.pair_dir/f'ARF-ee56fa4.{k}') for k in ('zip','tar')]
        result=dict(boundary='Actual separate client/origin processes; signed TLS; independent cmp; receipt claims are receiver attestation, not remote proof; application-paced loopback not WAN',seed=a.seed,cases=[])
        for name,o,n in pairs:result['cases'].append(run_case(root,name,o,n,2,a.seed));a.output.write_text(json.dumps(result,indent=2)+'\n')
        result['summary']=summary(result['cases']);a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result['summary'].items() if k!='paired'},indent=2))
