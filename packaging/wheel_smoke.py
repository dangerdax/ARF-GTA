"""Exercise the installed CLI outside the repo; generate ephemeral test credentials."""
import hashlib
import http.client
import socket
import ssl
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fusion_release.test_support import tls_fixture,client_tls_fixture

def main(exe):
    exe=str(Path(exe).resolve())
    with tempfile.TemporaryDirectory(prefix='fusion-wheel-smoke-') as tmp:
        d=Path(tmp)
        ca,cert,tlskey=tls_fixture(d/'tls')
        # CLI process sees no checkout, compiler, or inherited PYTHONPATH.
        env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','ARF_RELEASE_TOKEN','PYTHONHOME')}
        env['PATH']=str(d/'no-compiler')
        def cli(*args,check=True):
            return subprocess.run([exe,*map(str,args)],cwd=d,env=env,capture_output=True,text=True,timeout=40,check=check)
        assert cli('--version').stdout.strip()=='Adaptive Relay Fabric 0.1.0a25'
        cli('build-native')
        for name in ('root','signer','next'):
            cli('keygen','--private',d/(name+'.key'),'--public',d/(name+'.pub'))
        token=cli('token-new','--output',d/'credential').stdout.strip()
        assert len(token)==64 and (d/'credential').stat().st_mode&0o077==0
        src1=d/'source1';src1.write_bytes(random.Random(12).randbytes(2*1024**2)+b'A'*(2*1024**2))
        src2=d/'source2';src2.write_bytes(src1.read_bytes()+b'update')
        v1=json.loads(cli('publish',src1,'--root',d/'store','--project','smoke','--version',1,'--signing-key',d/'signer.key','--compress').stdout)
        v2=json.loads(cli('publish',src2,'--root',d/'store','--project','smoke','--version',2,'--signing-key',d/'next.key','--reference-base',src1).stdout)
        assert v2['reference_status']=='retained',v2
        src3=d/'source3';raw=bytearray(src2.read_bytes());raw[1024:2048]=b'X'*1024;src3.write_bytes(raw+b'B'*(8*1024**2))
        v3=json.loads(cli('publish',src3,'--root',d/'store','--project','smoke','--version',3,'--signing-key',d/'next.key','--segment-base-release',v2['release_id']).stdout)
        assert v3['segment_status']=='retained',v3
        src4=d/'source4';raw=bytearray(src3.read_bytes());raw[2048:3072]=b'Y'*1024;src4.write_bytes(raw)
        v4=json.loads(cli('publish',src4,'--root',d/'store','--project','smoke','--version',4,'--signing-key',d/'next.key','--window-base-release',v3['release_id']).stdout)
        assert v4['segment_status']=='retained',v4
        for gen,name in ((1,'signer'),(2,'next')):
            cli('issue-trust','--root-key',d/'root.key','--project','smoke','--generation',gen,'--allow-key',d/(name+'.pub'),'--output',d/f'trust{gen}.json')
        acl={'schema':'arf-acl/1','generation':1,'clients':[{'id':'smoke','token_sha256':token,'release_ids':[v1['release_id'],v2['release_id'],v3['release_id'],v4['release_id']],
              'expires':int(time.time())+300,'concurrency':2,'requests_per_minute':2000}]}
        (d/'acl.json').write_text(json.dumps(acl));(d/'acl.json').chmod(0o600)
        server=subprocess.Popen([exe,'serve','--root',str(d/'store'),'--acl',str(d/'acl.json'),'--cert',cert,'--tls-key',tlskey,'--port','0','--tcp-nodelay'],
                                cwd=d,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            ready=server.stdout.readline().strip()
            assert ready.startswith('HTTPS alpha listening on '),ready
            origin='https://localhost:'+ready.rsplit(':',1)[1]
            assert cli('health','--origin',origin,'--ca',ca).stdout.strip()=='ready'
            def get(info,gen,name,check=True,strategy="auto"):
                return cli('get',d/'artifact','--origin',origin,'--ca',ca,'--token-file',d/'credential',
                    '--public-key',d/(name+'.pub'),'--root-public-key',d/'root.pub','--trust-policy',d/f'trust{gen}.json','--policy-generation',gen,
                    '--release-id',info['release_id'],'--sha256',info['sha256'],'--project','smoke','--version',info['version'],
                    '--state',d/'state','--cache-mib',0,'--learn','--strategy',strategy,check=check)
            cold=json.loads(get(v1,1,'signer').stdout);assert cold['layout']=='whole-zstd',cold;assert cold['decision']['learning_profile']['persisted'];print('cold:',json.dumps(cold))
            assert (d/'artifact').read_bytes()==src1.read_bytes()
            updated=json.loads(get(v2,2,'next',strategy='reference-zstd').stdout);assert updated['layout']=='reference-zstd';assert updated['decision']['learning_profile']['source']=='verified-prior-transfer';print('updated:',json.dumps(updated))
            assert (d/'artifact').read_bytes()==src2.read_bytes()
            seg=json.loads(get(v3,2,'next',strategy='segmented-reference').stdout);assert seg['layout']=='segmented-reference';print('segmented:',json.dumps(seg))
            assert (d/'artifact').read_bytes()==src3.read_bytes()
            # Damage a local dictionary window; signed raw fallback must restore it.
            with (d/'artifact').open('r+b') as f:f.seek(4096);f.write(b'corrupt')
            win=json.loads(get(v4,2,'next',strategy='window-reference').stdout);assert win['layout']=='window-reference';print('window:',json.dumps(win))
            assert (d/'artifact').read_bytes()==src4.read_bytes()
            assert get(v1,1,'signer',check=False).returncode!=0
            assert (d/'artifact').read_bytes()==src4.read_bytes()
            # Independently pinned verifier/receiver keys and trusted TLS SPKI.
            for role in ('receiver','verifier'):
                cli('keygen','--private',d/(role+'.key'),'--public',d/(role+'.pub'))
            peer_pin=cli('tls-spki',cert).stdout.strip()
            challenge=cli('receipt-issue','--ledger',d/'receipt-ledger.sqlite','--origin',origin,'--public-key',d/'next.pub','--root-public-key',d/'root.pub','--trust-policy',d/'trust2.json',
                          '--receiver-public-key',d/'receiver.pub','--verifier-key',d/'verifier.key','--audience','a'*64,'--release-id',v4['release_id'],'--sha256',v4['sha256'],
                          '--tls-spki-sha256',peer_pin,'--project','smoke','--version',4,'--policy-generation',2,'--artifact-bytes',v4['size'],'--strategy','whole')
            (d/'challenge.json').write_text(challenge.stdout)
            # Force an actual new installation; no preexisting output.
            receipt_args=['get',d/'receipt-artifact','--origin',origin,'--ca',ca,'--token-file',d/'credential','--public-key',d/'next.pub','--root-public-key',d/'root.pub',
                          '--trust-policy',d/'trust2.json','--policy-generation',2,'--release-id',v4['release_id'],'--sha256',v4['sha256'],'--project','smoke','--version',4,
                          '--state',d/'receipt-state','--cache-mib',0,'--strategy','whole','--receipt-key',d/'receiver.key','--receipt-challenge',d/'challenge.json',
                          '--receipt-verifier-public-key',d/'verifier.pub']
            got=cli(*receipt_args);receipt_result=json.loads(got.stdout);assert receipt_result['receipt_status']=='signed'
            assert (d/'receipt-artifact').read_bytes()==src4.read_bytes()
            (d/'receipt-result.json').write_text(got.stdout)
            args=['receipt-accept',d/'receipt-result.json','--ledger',d/'receipt-ledger.sqlite','--receiver-public-key',d/'receiver.pub','--verifier-public-key',d/'verifier.pub']
            assert json.loads(cli(*args).stdout)['accepted']
            assert cli(*args,check=False).returncode==3
            assert cli(*receipt_args,check=False).returncode==3
            print('PASS installed signed receipt challenge, peer pin, exact installation, verifier acceptance and both replay denials')
            print('PASS compiler-free installed CLI, compressed, signed reference segmented and window-addressed delivery, passive learning, ACL, signed root policy, exact update, old-key rollback denial')
        finally:
            server.terminate()
            try:server.wait(timeout=5)
            except subprocess.TimeoutExpired:server.kill();server.wait()
        # Separate installed hardened-origin mode, with trusted client CA and
        # actual certificate-bound grant rather than bearer alone.
        client_ca,clients=client_tls_fixture(d/'client-ca',['enrolled','rotated','monitor'])
        old_pin=cli('tls-spki',clients['enrolled'][0]).stdout.strip()
        new_pin=cli('tls-spki',clients['rotated'][0]).stdout.strip()
        acl2={'schema':'arf-acl/2','generation':1,'clients':[dict(acl['clients'][0],client_spki_sha256=[old_pin])]}
        path=d/'acl2.json';path.write_text(json.dumps(acl2));path.chmod(0o600)
        security=d/'security.sqlite'
        server=subprocess.Popen([exe,'serve','--root',str(d/'store'),'--acl',str(path),'--cert',cert,'--tls-key',tlskey,'--port','0','--tcp-nodelay',
                                '--client-ca',client_ca,'--security-state',str(security)],cwd=d,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            ready=server.stdout.readline().strip();assert ready.startswith('HTTPS alpha listening on '),ready
            origin='https://localhost:'+ready.rsplit(':',1)[1]
            def credential(who):
                return ['--client-cert',clients[who][0],'--client-key',clients[who][1],'--tls-spki-sha256',peer_pin]
            assert cli('health','--origin',origin,'--ca',ca,*credential('enrolled')).stdout.strip()=='ready'
            assert cli('health','--origin',origin,'--ca',ca,check=False).returncode!=0
            def secure(who,check=True):
                return cli('get',d/'secure-artifact','--origin',origin,'--ca',ca,'--token-file',d/'credential',
                    '--public-key',d/'next.pub','--root-public-key',d/'root.pub','--trust-policy',d/'trust2.json','--policy-generation',2,
                    '--release-id',v4['release_id'],'--sha256',v4['sha256'],'--project','smoke','--version',4,'--state',d/'secure-state','--cache-mib',0,'--strategy','whole',
                    *credential(who),check=check)
            assert json.loads(secure('enrolled').stdout)['layout']=='whole'
            assert (d/'secure-artifact').read_bytes()==src4.read_bytes()
            assert secure('rotated',check=False).returncode==3
            acl2['generation']=2;acl2['clients'][0]['client_spki_sha256']=[new_pin]
            temp=d/'acl2.next';temp.write_text(json.dumps(acl2));temp.chmod(0o600);temp.replace(path)
            assert secure('enrolled',check=False).returncode==3
            assert json.loads(secure('rotated').stdout)['layout']=='existing'
            journal=json.loads(cli('security-events','--security-state',security).stdout)
            assert journal['generation']==2 and any(e['event']['code']=='PEER_DENIED' for e in journal['events'])
            print('PASS installed mutual TLS, exact artifact, wrong peer denied, live certificate revocation, verified redacted journal')
        finally:
            server.terminate()
            try:server.wait(timeout=5)
            except subprocess.TimeoutExpired:server.kill();server.wait()
        # Offline independent witness commands and exact approved ACL enforcement.
        wstate=d/'witness-state.sqlite';wexport=d/'witness-export.json';approval=d/'witness-approval.json'
        cli('security-state-init','--security-state',wstate,'--acl',path)
        cli('keygen','--private',d/'witness.key','--public',d/'witness.pub')
        wexport.write_text(cli('security-export','--security-state',wstate).stdout)
        cli('witness-sign','--export',wexport,'--acl',path,'--witness-key',d/'witness.key',
            '--origin-id','smoke-origin','--output',approval,'--enroll')
        monitor_pin=cli('tls-spki',clients['monitor'][0]).stdout.strip()
        wargs=['--pilot','--monitor-spki-sha256',monitor_pin,'--witness-approval',str(approval),'--witness-public-key',str(d/'witness.pub'),'--witness-origin-id','smoke-origin','--resource-guard','--pending-connections','2','--handshake-seconds','1','--header-seconds','2','--response-seconds','30','--max-requests-per-connection','2']
        inspect=lambda:json.loads(cli('witness-check','--security-state',wstate,'--approval',approval,
            '--witness-public-key',d/'witness.pub','--origin-id','smoke-origin').stdout)
        assert inspect()['installed'] is True and inspect()['remaining_events']==2048
        server=subprocess.Popen([exe,'serve','--root',str(d/'store'),'--acl',str(path),'--cert',cert,'--tls-key',tlskey,'--port','0',
            '--client-ca',client_ca,'--security-state',str(wstate),*wargs],cwd=d,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            ready=server.stdout.readline().strip();assert ready.startswith('HTTPS alpha listening on '),ready
            origin='https://localhost:'+ready.rsplit(':',1)[1]
            status_args=['pilot-status','--origin',origin,'--ca',ca]
            observed=json.loads(cli(*status_args,*credential('monitor')).stdout)
            assert observed['ready'] and observed['remaining_witness_events']==2048
            assert cli(*status_args,*credential('rotated'),check=False).returncode==4
            # Healthy service with insufficient budget for the caller's
            # requested margin is separately actionable, not an outage.
            assert cli(*status_args,*credential('monitor'),'--min-witness-events','2049',check=False).returncode==5
            assert secure('monitor',check=False).returncode==3
            print('PASS installed strict pilot, dedicated monitor, verified budget and data-plane separation')
            # Exercise the installed guarded server with a bounded incomplete TLS
            # connection and ambiguous framing. No external traffic.
            context=ssl.create_default_context(cafile=ca);context.load_cert_chain(*clients['rotated'])
            port=int(ready.rsplit(':',1)[1])
            with socket.create_connection(('127.0.0.1',port),timeout=4) as raw:
                try:assert raw.recv(1)==b''
                except ConnectionResetError:pass
            with socket.create_connection(('127.0.0.1',port),timeout=4) as raw:
                with context.wrap_socket(raw,server_hostname='localhost') as bad:
                    bad.sendall(b'GET /healthz HTTP/1.1\r\nHost: localhost\r\nContent-Length: 1\r\n\r\n')
                    response=http.client.HTTPResponse(bad);response.begin();assert response.status==400 and response.read()==b''
            assert cli('health','--origin',origin,'--ca',ca,*credential('rotated')).stdout.strip()=='ready'
            (d/'secure-artifact').unlink()
            assert json.loads(secure('rotated').stdout)['layout']=='whole'
            assert (d/'secure-artifact').read_bytes()==src4.read_bytes()
            assert secure('enrolled',check=False).returncode==3
            original=path.read_bytes()
            acl2['generation']=3;temp.write_text(json.dumps(acl2));temp.chmod(0o600);temp.replace(path)
            assert secure('rotated',check=False).returncode!=0
            temp.write_bytes(original);temp.chmod(0o600);temp.replace(path)
            assert json.loads(secure('rotated').stdout)['layout']=='existing'
            assert inspect()['verified'] and inspect()['remaining_events']<2048
        finally:
            server.terminate()
            try:server.wait(timeout=5)
            except subprocess.TimeoutExpired:server.kill();server.wait()
        # The pinned witness floor must not silently bootstrap an empty database.
        # The installed recovery CLI validates the complete logical state and
        # creates a new private database without overwriting its source.
        backup=d/'witness-backup.sqlite';restored=d/'witness-restored.sqlite'
        recovery_args=['--acl',path,'--approval',approval,'--witness-public-key',d/'witness.pub','--origin-id','smoke-origin']
        assert cli('security-backup','--security-state',wstate,'--output',backup,*recovery_args,check=False).returncode!=0
        b=json.loads(cli('security-backup','--security-state',wstate,'--output',backup,*recovery_args,'--offline').stdout)
        assert b['operation']=='backup' and not b['promoted']
        assert b['file_sha256']==hashlib.sha256(backup.read_bytes()).hexdigest()
        assert cli('security-backup','--security-state',wstate,'--output',backup,*recovery_args,'--offline',check=False).returncode!=0
        r=json.loads(cli('security-restore','--backup',backup,'--output',restored,*recovery_args,'--offline').stdout)
        assert r['operation']=='restore' and r['journal_head']==b['journal_head'] and not r['promoted']
        assert cli('security-export','--security-state',wstate).stdout==cli('security-export','--security-state',restored).stdout
        # Quarantine the entire source database set, never silently delete WAL.
        for suffix in ('','-wal','-shm','-journal'):
            old=Path(str(wstate)+suffix)
            if old.exists():old.rename(d/('witness-quarantine.sqlite'+suffix))
        print('PASS installed verified offline backup and restore, no-overwrite and exact logical equality')
        missing=subprocess.run([exe,'serve','--root',str(d/'store'),'--acl',str(path),'--cert',cert,'--tls-key',tlskey,'--port','0',
            '--client-ca',client_ca,'--security-state',str(wstate),*wargs],cwd=d,env=env,capture_output=True,text=True,timeout=15)
        assert missing.returncode!=0 and not wstate.exists()
        cli('security-restore','--backup',backup,'--output',wstate,*recovery_args,'--offline')
        server=subprocess.Popen([exe,'serve','--root',str(d/'store'),'--acl',str(path),'--cert',cert,'--tls-key',tlskey,'--port','0',
            '--client-ca',client_ca,'--security-state',str(wstate),*wargs],cwd=d,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            ready=server.stdout.readline().strip();assert ready.startswith('HTTPS alpha listening on '),ready
            origin='https://localhost:'+ready.rsplit(':',1)[1]
            (d/'secure-artifact').unlink()
            assert json.loads(secure('rotated').stdout)['layout']=='whole'
            assert (d/'secure-artifact').read_bytes()==src4.read_bytes()
            assert secure('enrolled',check=False).returncode==3
            assert json.loads(cli('pilot-status','--origin',origin,'--ca',ca,*credential('monitor')).stdout)['ready']
        finally:
            server.terminate()
            try:server.wait(timeout=5)
            except subprocess.TimeoutExpired:server.kill();server.wait()
        print('PASS installed restored origin: exact authorized transfer, revoked peer denied')
        print('PASS installed offline witness enrollment, exact ACL enforcement, persisted floor and missing-state refusal')
        print('PASS installed resource guard handshake deadline, strict empty HTTP denial, readiness and exact transfer')
if __name__=='__main__':main(sys.argv[1])
