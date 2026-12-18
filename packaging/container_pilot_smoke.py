"""CI-only controlled pilot smoke across two Docker network namespaces.

No external data-plane traffic. Test PKI and fixtures are disposable; only
explicitly selected non-secret report values survive. Linux Docker runner
requires sudo for numeric UID ownership on disposable bind-mount fixtures.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.x509.oid import ExtendedKeyUsageOID,NameOID
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from fusion_release.chunks import build
from fusion_release.metadata import key_id
from fusion_release.state_recovery import verified_state_copy
from fusion_release.tls_identity import certificate_pin
from fusion_release.trust import issue
from test_witness_origin import WitnessFixture

UID=10001
def put(source,dest,mode=0o600):
    shutil.copyfile(source,dest);dest.chmod(mode)

def server_tls(d):
    ca_key=Ed25519PrivateKey.generate();key=Ed25519PrivateKey.generate()
    now=datetime.datetime.now(datetime.timezone.utc)
    issuer=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'disposable ARF pilot CA')])
    ca=(x509.CertificateBuilder().subject_name(issuer).issuer_name(issuer).public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(days=1))
        .not_valid_after(now+datetime.timedelta(days=1)).add_extension(x509.BasicConstraints(ca=True,path_length=0),True)
        .add_extension(x509.KeyUsage(True,False,False,False,False,True,True,None,None),True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()),False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),False).sign(ca_key,None))
    subject=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'arf-origin')])
    cert=(x509.CertificateBuilder().subject_name(subject).issuer_name(issuer).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(days=1))
        .not_valid_after(now+datetime.timedelta(days=1)).add_extension(x509.BasicConstraints(ca=False,path_length=None),True)
        .add_extension(x509.KeyUsage(True,False,False,False,False,False,False,None,None),True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()),False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),False)
        .add_extension(x509.SubjectAlternativeName([x509.DNSName('arf-origin'),x509.DNSName('localhost')]),False)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),False).sign(ca_key,None))
    paths=[d/'ca.pem',d/'server.pem',d/'server.key']
    paths[0].write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    paths[1].write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    paths[2].write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    paths[2].chmod(0o600)
    return paths

def execute(image,output):
    build();output=Path(output).resolve()
    name='arf-pilot-'+uuid.uuid4().hex[:12];network=name+'-isolated'
    gates={}
    def docker(*args,check=True,timeout=90):
        r=subprocess.run(['docker',*map(str,args)],capture_output=True,text=True,timeout=timeout)
        if check and r.returncode:
            # Avoid artifact/credential contents in CI logs.
            raise RuntimeError(f'docker {args[0]} failed ({r.returncode}): {r.stderr[-500:]}')
        return r
    def root(*args):
        return subprocess.run(['sudo','-n',*map(str,args)],check=True,capture_output=True)
    def mount(src,dst,ro=True):
        return ['--mount',f'type=bind,source={src},target={dst}'+(',readonly' if ro else '')]
    limits=['--read-only','--cap-drop','ALL','--security-opt','no-new-privileges',
            '--pids-limit','64','--memory','512m','--cpus','2','--ulimit','nofile=256:256','--tmpfs','/tmp:rw,nosuid,nodev,noexec,size=64m']
    with tempfile.TemporaryDirectory(prefix='arf-container-pilot-') as td:
        d=Path(td);fixture=d/'fixture';fixture.mkdir(mode=0o700)
        f=WitnessFixture(fixture,capacity=2048)
        tls=d/'tls';tls.mkdir(mode=0o700);ca,cert,key=server_tls(tls);pin=certificate_pin(cert.read_bytes())
        dirs={k:d/k for k in ('origin','witness','state','monitor','client','work','store')}
        for path in dirs.values():path.mkdir(mode=0o700)
        # Only explicit operator-approved files are mounted; the witness and
        # publisher private keys never enter origin/client containers.
        for source,target in ((cert,'server.pem'),(key,'server.key'),(f.acl,'acl.json'),(f.client_ca,'client-ca.pem')):
            put(source,dirs['origin']/target)
        put(f.approval,dirs['witness']/'approval.json',0o444)
        put(f.witness_pub,dirs['witness']/'witness.pub',0o444)
        verified_state_copy(f.state,dirs['state']/'origin.sqlite',f.acl,f.approval,f.witness_pub,'witness-lab',offline=True)
        shutil.copytree(f.store,dirs['store'],dirs_exist_ok=True)
        monitor_cert,monitor_key=f.clients['new'];data_cert,data_key=f.clients['old']
        for source,target in ((ca,'server-ca.pem'),(monitor_cert,'monitor.pem'),(monitor_key,'monitor.key')):
            put(source,dirs['monitor']/target)
        for source,target in ((ca,'server-ca.pem'),(data_cert,'client.pem'),(data_key,'client.key'),
                              (monitor_cert,'other.pem'),(monitor_key,'other.key')):
            put(source,dirs['client']/target)
        for label,value in [('token',f.token),('wrong-token','0'*64)]:
            p=dirs['client']/label;p.write_text(value+'\n');p.chmod(0o600)
        root_key=Ed25519PrivateKey.generate()
        for k,public in [('publisher.pub',f.pub.public_key()),('root.pub',root_key.public_key())]:
            (dirs['client']/k).write_bytes(public.public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        (dirs['client']/'trust.json').write_bytes(issue(root_key,'witness',1,[key_id(f.pub.public_key())]))
        try:
            root('chown','-R',f'{UID}:{UID}',*dirs.values())
            # No host port publication; isolated bridge, explicit acknowledgement.
            docker('network','create','--internal',network)
            gates['missing_configuration_refused']=docker('run','--rm','--network','none',*limits,image,check=False).returncode!=0
            env=['-e','ARF_CONTROLLED_NETWORK=1','-e','ARF_ORIGIN_ID=witness-lab','-e',f"ARF_MONITOR_SPKI_SHA256={f.pins['new']}",'-e',f'ARF_SERVER_SPKI_SHA256={pin}']
            binds=[]
            for k,target,ro in (('origin','/run/fusion/origin',True),('witness','/run/fusion/witness',True),
                                ('state','/var/lib/arf-fusion-security',False),('monitor','/run/fusion/monitor',True),('store','/srv/releases',True)):
                binds+=mount(dirs[k],target,ro)
            docker('run','-d','--name',name,'--network',network,'--network-alias','arf-origin',*limits,*env,*binds,image)
            def inspect():return json.loads(docker('inspect',name).stdout)[0]
            def wait_healthy():
                stop=time.monotonic()+50
                while time.monotonic()<stop:
                    i=inspect()
                    if i['State']['Status']!='running':raise RuntimeError('origin container stopped')
                    if i['State']['Health']['Status']=='healthy':return i
                    time.sleep(1)
                raise RuntimeError('container healthcheck did not become healthy')
            i=wait_healthy();hc=i['HostConfig']
            gates['origin_runtime_isolation']=(i['Config']['User']=='10001:10001' and hc['ReadonlyRootfs'] and not hc['Privileged']
                and 'ALL' in hc['CapDrop'] and any('no-new-privileges' in x for x in hc['SecurityOpt'])
                and hc['PidsLimit']==64 and hc['Memory']==512*1024**2 and hc['NetworkMode']==network
                and not any((i['NetworkSettings'].get('Ports') or {}).values()))
            # Verify effective kernel controls, not only Docker configuration.
            status=docker('exec',name,'/opt/arf/bin/python','-c','print(open("/proc/self/status").read())').stdout
            fields=dict(line.split(':',1) for line in status.splitlines() if ':' in line)
            gates['kernel_no_new_privileges']=fields.get('NoNewPrivs','').strip()=='1'
            gates['kernel_no_effective_capabilities']=int(fields.get('CapEff','-1').strip(),16)==0
            gates['kernel_nonroot_identity']=fields.get('Uid','').split()==[str(UID)]*4
            gates['kernel_seccomp_filter']=fields.get('Seccomp','').strip()=='2'
            gates['runtime_root_write_denied']=docker('exec',name,'/opt/arf/bin/python','-c','open("/opt/arf/.qualification-write","w").close()',check=False).returncode!=0
            gates['network_is_internal']=json.loads(docker('network','inspect',network).stdout)[0]['Internal'] is True
            monitor=json.loads(docker('exec',name,'/opt/arf/bin/pilot-container','probe').stdout)
            gates['pinned_local_monitor']=monitor['ready'] and monitor['remaining_witness_events']>=32
            client=['run','--rm','--network',network,*limits,*mount(dirs['client'],'/client'),*mount(dirs['work'],'/work',False)]
            def fetch(label,token='token',who='client'):
                credentials=['--client-cert',f'/client/{who}.pem','--client-key',f'/client/{who}.key'] if who else []
                return docker(*client,'--entrypoint','/opt/arf/bin/arf-fusion',image,'get','/work/'+label,
                    '--origin','https://arf-origin:8443','--ca','/client/server-ca.pem','--tls-spki-sha256',pin,
                    *credentials,'--token-file',f'/client/{token}',
                    '--public-key','/client/publisher.pub','--root-public-key','/client/root.pub','--trust-policy','/client/trust.json',
                    '--policy-generation','1','--release-id',f.rel['release_id'],'--sha256',f.rel['sha256'],
                    '--project','witness','--version','1','--state','/work/state-'+label,'--strategy','whole','--cache-mib','0',check=False)
            def exact(label):
                expected=hashlib.sha256(f.src.read_bytes()).hexdigest()
                result=root('sha256sum',dirs['work']/label).stdout.decode().split()[0]
                return result==expected
            permitted=fetch('exact-first')
            gates['verified_cross_namespace_transfer']=permitted.returncode==0 and exact('exact-first')
            gates['wrong_token_denied']=fetch('wrong','wrong-token').returncode==3
            gates['monitor_credential_data_denied']=fetch('wrong-peer',who='other').returncode==3
            gates['missing_client_certificate_denied']=fetch('no-client-cert',who=None).returncode!=0
            for label in ('wrong','wrong-peer','no-client-cert'):
                gates['no_negative_output_'+label]=root('test','!','-e',dirs['work']/label).returncode==0
            remote_code=("from fusion_release.client import HTTPS;import sys;"
                "c=HTTPS('https://arf-origin:8443','unused','/client/server-ca.pem',tls_spki_pin=sys.argv[1],client_cert='/client/other.pem',client_key='/client/other.key');"
                "r=c.request('/statusz');assert r.status==404 and r.read()==b'';c.close()")
            gates['remote_monitor_denied']=docker(*client,'--entrypoint','/opt/arf/bin/python',image,'-c',remote_code,pin,check=False).returncode==0
            docker('stop','-t','15',name);docker('start',name);wait_healthy()
            restored=fetch('exact-restart')
            gates['persistent_restart_exact']=restored.returncode==0 and exact('exact-restart')
            monitor2=json.loads(docker('exec',name,'/opt/arf/bin/pilot-container','probe').stdout)
            gates['restart_preserves_witness_floor']=monitor2['ready'] and monitor2['remaining_witness_events']<monitor['remaining_witness_events']
            result=dict(schema='arf-container-pilot-smoke/1',scope='separate Docker network namespaces on one Linux host, not WAN',
                        image_id=i['Image'],gates=gates,all_passed=all(gates.values()))
            output.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n');print(json.dumps(result),flush=True)
            assert result['all_passed']
        finally:
            docker('rm','-f',name,check=False)
            docker('network','rm',network,check=False)
            root('chown','-R',f'{os.getuid()}:{os.getgid()}',*dirs.values())
def main():
    p=argparse.ArgumentParser();p.add_argument('--image',required=True);p.add_argument('--output',required=True)
    a=p.parse_args();execute(a.image,a.output)
if __name__=='__main__':main()
