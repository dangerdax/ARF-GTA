"""ARF Fusion release alpha publisher/service/client. Controlled environments only."""
import argparse
import http.client
import ssl
import sqlite3
import sys
from urllib.parse import urlsplit
import json
import os
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .chunks import build
from .metadata import private_from_pem,public_from_pem,key_id,IntegrityError,canonical,digest,_unique
from .access import new_token,token_digest
from .trust import issue,MAX_POLICY,verify_policy
from .store import publish
from .server import Server
from .client import download
from .policy import STRATEGIES
from .tls_identity import PeerIdentityError

def keygen(private_path,public_path):
    private_path=Path(private_path);public_path=Path(public_path)
    if private_path.exists() or public_path.exists():raise FileExistsError('refuse to overwrite signing keys')
    key=Ed25519PrivateKey.generate()
    fd=os.open(private_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:
        f.write(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    with open(public_path,'xb') as f:f.write(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))

def receipt_private(path):
    import stat
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0))
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_mode&0o077:raise ValueError('receipt signing key must be an owner-only regular file')
        return private_from_pem(f.read(8192))

def _main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--version',action='version',version='Adaptive Relay Fabric 0.1.0a25');sub=p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('build-native')
    health=sub.add_parser('health',help='local HTTPS readiness probe');health.add_argument('--origin',required=True);health.add_argument('--ca')
    health.add_argument('--client-cert');health.add_argument('--client-key');health.add_argument('--tls-spki-sha256')
    status=sub.add_parser('pilot-status',help='certificate-pinned loopback readiness and counter snapshot')
    for name in ('origin','ca','client-cert','client-key','tls-spki-sha256'):
        status.add_argument('--'+name,required=True)
    status.add_argument('--min-witness-events',type=int,default=32,help='exit 5 when verified budget is below threshold')
    k=sub.add_parser('keygen');k.add_argument('--private',required=True);k.add_argument('--public',required=True)
    trust=sub.add_parser('issue-trust',help='sign an explicit project policy with an offline root')
    trust.add_argument('--root-key',required=True);trust.add_argument('--project',required=True);trust.add_argument('--generation',type=int,required=True)
    trust.add_argument('--allow-key',action='append',default=[],help='PEM public key; repeat; no keys revokes all signing keys')
    trust.add_argument('--valid-days',type=int,default=7);trust.add_argument('--output',required=True)
    tok=sub.add_parser('token-new',help='generate a private 256-bit credential file and print its hash')
    tok.add_argument('--output',required=True)
    pub=sub.add_parser('publish');pub.add_argument('artifact');pub.add_argument('--root',required=True);pub.add_argument('--project',required=True);pub.add_argument('--version',required=True,type=int);pub.add_argument('--signing-key',required=True);pub.add_argument('--valid-days',type=int,default=30);pub.add_argument('--compress',action='store_true',help='publish signed Zstd representations (release/2)');pub.add_argument('--reference-base',help='explicit prior artifact file for bounded signed reference representation (<=8 MiB)');pub.add_argument('--segment-base-release',help='immutable older same-signer release ID for signed segmented reference (ACL required)');pub.add_argument('--window-base-release',help='immutable older same-signer release ID for window-addressed release/5');pub.add_argument('--exhaustive-window-publish',action='store_true',help='disable release/5 heuristic and monotone budget pruning');pub.add_argument('--min-pack-savings-pct',type=int,default=8,help='retain only representations saving at least this percentage (1–90)')
    srv=sub.add_parser('serve');srv.add_argument('--root',required=True);srv.add_argument('--cert',required=True);srv.add_argument('--tls-key',required=True);srv.add_argument('--port',type=int,default=8443);srv.add_argument('--bind',default='127.0.0.1');srv.add_argument('--controlled-network',action='store_true');srv.add_argument('--max-connections',type=int,default=16);srv.add_argument('--acl',help='deny-by-default access policy JSON');srv.add_argument('--tcp-nodelay',action='store_true',help='experimental low-latency TCP option; benchmark in your environment')
    srv.add_argument('--client-ca',help='enable mandatory mutual TLS using explicit client CA')
    srv.add_argument('--security-state',help='owner-only durable ACL checkpoint and bounded security journal')
    srv.add_argument('--audit-capacity',type=int,default=2048)
    srv.add_argument('--resource-guard',action='store_true',help='opt-in bounded connection phases and strict GET profile')
    for name,typ in (('pending-connections',int),('handshake-seconds',float),('header-seconds',float),('response-seconds',float),
                     ('max-head-bytes',int),('max-line-bytes',int),('max-fields',int),('max-requests-per-connection',int)):
        srv.add_argument('--'+name,type=typ)
    srv.add_argument('--pilot',action='store_true',help='require witnessed mTLS, resource guard and monitor pin')
    srv.add_argument('--monitor-spki-sha256',help='dedicated loopback monitor client public-key SHA-256')
    srv.add_argument('--witness-approval',help='independent signed ACL approval + journal checkpoint')
    srv.add_argument('--witness-public-key',help='independently provisioned Ed25519 witness public key')
    srv.add_argument('--witness-origin-id',help='independent service identity; all three witness flags required')
    init=sub.add_parser('security-state-init',help='offline initialize a new private state from trusted ACL/2 (no listening)')
    init.add_argument('--security-state',required=True);init.add_argument('--acl',required=True);init.add_argument('--audit-capacity',type=int,default=2048)
    ex=sub.add_parser('security-export',help='export verified state for separate witness review')
    ex.add_argument('--security-state',required=True)
    ws=sub.add_parser('witness-sign',help='offline independent witness: approve exact ACL and observed journal floor')
    for arg in ('export','acl','witness-key','origin-id','output'):
        ws.add_argument('--'+arg,required=True)
    enroll=ws.add_mutually_exclusive_group(required=True)
    enroll.add_argument('--enroll',action='store_true',help='explicit first enrollment only; never for recovery')
    enroll.add_argument('--previous',help='latest independently retained approval, required for rotation')
    wc=sub.add_parser('witness-check',help='verify stored journal lineage and report remaining continuation budget')
    for arg in ('security-state','approval','witness-public-key','origin-id'):
        wc.add_argument('--'+arg,required=True)
    backup=sub.add_parser('security-backup',help='offline verified logical backup to a new private SQLite file')
    restore=sub.add_parser('security-restore',help='offline verify and stage a backup to a new private SQLite file')
    backup.add_argument('--security-state',required=True)
    restore.add_argument('--backup',required=True)
    for cmd in (backup,restore):
        for arg in ('output','acl','approval','witness-public-key','origin-id'):
            cmd.add_argument('--'+arg,required=True)
        cmd.add_argument('--offline',action='store_true',required=True,help='confirm service and competing writers are stopped; no automatic promotion')
    audit=sub.add_parser('security-events',help='export and verify redacted local security journal');audit.add_argument('--security-state',required=True)
    get=sub.add_parser('get');get.add_argument('output');get.add_argument('--origin',required=True);get.add_argument('--ca');get.add_argument('--public-key',required=True);get.add_argument('--release-id',required=True);get.add_argument('--sha256',required=True);get.add_argument('--project',required=True);get.add_argument('--version',required=True,type=int);get.add_argument('--state',required=True);get.add_argument('--cache-mib',type=int,default=128);get.add_argument('--previous');get.add_argument('--whole',action='store_true');get.add_argument('--strategy',choices=STRATEGIES,default='auto');get.add_argument('--no-reference',action='store_true',help='exclude conditional reference patches from auto selection');get.add_argument('--link-mbps',type=float,default=100.0);get.add_argument('--rtt-ms',type=float,default=20.0);get.add_argument('--learn',action='store_true',help='use and update local verified-transfer measurements; no network probes');get.add_argument('--root-public-key');get.add_argument('--trust-policy');get.add_argument('--policy-generation',type=int);get.add_argument('--token-file',help='private 256-bit bearer credential file')
    get.add_argument('--client-cert');get.add_argument('--client-key')
    get.add_argument('--tls-spki-sha256',help='independently trusted TLS public-key SHA-256 pin')
    get.add_argument('--receipt-verifier-public-key',help='independently trusted verifier public key')
    pin_cmd=sub.add_parser('tls-spki',help='compute SPKI pin from an independently trusted PEM certificate')
    pin_cmd.add_argument('certificate')
    get.add_argument('--receipt-key',help='separate owner-only Ed25519 receiver key')
    get.add_argument('--receipt-challenge',help='verifier-issued JSON challenge (root trust required)')
    challenge=sub.add_parser('receipt-issue',help='issue a bound one-use receipt challenge')
    for arg in ('ledger','origin','public-key','root-public-key','trust-policy','receiver-public-key','verifier-key','audience','release-id','sha256','tls-spki-sha256','project'):
        challenge.add_argument('--'+arg,required=True)
    for arg in ('version','policy-generation','artifact-bytes'):
        challenge.add_argument('--'+arg,required=True,type=int)
    challenge.add_argument('--strategy',choices=STRATEGIES,default='auto')
    challenge.add_argument('--ttl',type=int,default=3600)
    accept=sub.add_parser('receipt-accept',help='verify and atomically consume a receipt')
    accept.add_argument('receipt',help='receipt JSON or get result containing receipt')
    accept.add_argument('--ledger',required=True);accept.add_argument('--receiver-public-key',required=True);accept.add_argument('--verifier-public-key',required=True)
    a=p.parse_args()
    if a.cmd in ('security-backup','security-restore'):
        from .state_recovery import verified_state_copy
        restore=a.cmd=='security-restore'
        result=verified_state_copy(a.backup if restore else a.security_state,a.output,
                                   a.acl,a.approval,a.witness_public_key,a.origin_id,
                                   restore=restore,offline=a.offline)
        print(canonical(result).decode('ascii'));return
    if a.cmd=='security-state-init':
        from .security_state import SecurityState
        from .access import AccessPolicy
        from .witness import policy_file
        policy_file(a.acl)
        fd=os.open(a.security_state,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
        state=SecurityState(a.security_state,a.audit_capacity)
        try:AccessPolicy(a.acl,require_mtls=True,security_state=state)
        finally:state.close()
        print('initialized offline');return
    if a.cmd=='security-export':
        from .security_state import read_export
        from .witness import validate_export
        print(canonical(validate_export(read_export(a.security_state))).decode('ascii'));return
    if a.cmd=='witness-sign':
        from .witness import load_export,policy_file,issue_approval,bounded_file,MAX_APPROVAL
        previous=bounded_file(a.previous,MAX_APPROVAL) if a.previous else None
        approval=issue_approval(load_export(a.export),policy_file(a.acl),receipt_private(a.witness_key),a.origin_id,previous)
        with open(a.output,'xb') as f:
            f.write(approval);f.flush();os.fsync(f.fileno())
        print('approved exact ACL');return
    if a.cmd=='witness-check':
        from .security_state import read_export
        from .witness import open_witness,check_lineage
        b=open_witness(a.approval,a.witness_public_key,a.origin_id)
        e=read_export(a.security_state)
        print(json.dumps(dict(verified=True,installed=e['policy']==b['approved_policy'],remaining_events=check_lineage(e,b))));return
    if a.cmd=='security-events':
        from .security_state import read_snapshot
        print(json.dumps(read_snapshot(a.security_state)));return
    if a.cmd=='tls-spki':
        from .tls_identity import certificate_pin
        print(certificate_pin(Path(a.certificate).read_bytes()));return
    if a.cmd in ('receipt-issue','receipt-accept'):
        from .receipts import ReceiptLedger,pins,MAX_RECEIPT
        receiver=public_from_pem(Path(a.receiver_public_key).read_bytes())
        verifier_private=receipt_private(a.verifier_key) if a.cmd=='receipt-issue' else None
        verifier=verifier_private.public_key() if verifier_private is not None else public_from_pem(Path(a.verifier_public_key).read_bytes())
        with ReceiptLedger(a.ledger,verifier) as ledger:
            if a.cmd=='receipt-issue':
                release=public_from_pem(Path(a.public_key).read_bytes())
                root=public_from_pem(Path(a.root_public_key).read_bytes())
                with open(a.trust_policy,'rb') as f:policy=verify_policy(f.read(MAX_POLICY+1),root,a.project,a.policy_generation)
                c=ledger.issue(pins(a.origin,policy,release,receiver,a.audience,a.release_id,a.sha256,a.project,a.version,a.artifact_bytes,a.tls_spki_sha256,a.strategy),verifier_private,ttl=a.ttl)
                print(canonical(c).decode('ascii'))
            else:
                with open(a.receipt,'rb') as f:raw=f.read(8*MAX_RECEIPT+1)
                if len(raw)>8*MAX_RECEIPT:raise ValueError('receipt input exceeds bound')
                obj=json.loads(raw,object_pairs_hook=_unique)
                raw=canonical(obj['receipt'] if type(obj) is dict and 'receipt' in obj else obj)
                b=ledger.accept(raw,receiver)
                print(json.dumps({'accepted':True,'receipt_sha256':digest(raw),'status':b['status'],'observed':b['observed']}))
        return
    if a.cmd=='build-native':build();return
    if a.cmd=='pilot-status':
        from .pilot import probe
        result,code=probe(a.origin,a.ca,a.client_cert,a.client_key,a.tls_spki_sha256,
                          min_witness_events=a.min_witness_events)
        print(canonical(result).decode('ascii'))
        if code:raise SystemExit(code)
        return
    if a.cmd=='health':
        u=urlsplit(a.origin)
        if u.scheme!='https' or u.hostname not in ('localhost','127.0.0.1','::1') or u.username or u.password or u.query or u.fragment or u.path not in ('','/'):
            p.error('health probe requires loopback HTTPS origin')
        from .client import HTTPS
        c=HTTPS(a.origin,'local-health-unused',a.ca,timeout=5,retries=0,tls_spki_pin=a.tls_spki_sha256,client_cert=a.client_cert,client_key=a.client_key)
        try:
            # Readiness accepts TLS auth but no grant; no bearer in health request.
            response=c.request('/healthz',{'Authorization':''})
            if response.status!=200:raise OSError('service not ready')
        finally:c.close()
        print('ready');return
    if a.cmd=='keygen':keygen(a.private,a.public);return
    if a.cmd=='token-new':
        token=new_token()
        fd=os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:f.write(token+'\n')
        print(token_digest(token));return
    if a.cmd=='issue-trust':
        root=private_from_pem(Path(a.root_key).read_bytes())
        keys=[key_id(public_from_pem(Path(path).read_bytes())) for path in a.allow_key]
        policy=issue(root,a.project,a.generation,keys,a.valid_days)
        with open(a.output,'xb') as f:f.write(policy)
        return
    if a.cmd=='publish':
        info=publish(a.root,a.artifact,a.project,a.version,private_from_pem(Path(a.signing_key).read_bytes()),a.valid_days,compress=a.compress,min_savings_pct=a.min_pack_savings_pct,reference_base=a.reference_base,segment_base_release=a.segment_base_release,window_base_release=a.window_base_release,window_prefilter=not a.exhaustive_window_publish)
        print(json.dumps(info));return
    token=os.environ.get('ARF_RELEASE_TOKEN','')
    if a.cmd=='get' and a.token_file:
        if token:p.error('choose token file or environment, never both')
        fd=os.open(a.token_file,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0))
        with os.fdopen(fd,'rb') as f:
            import stat
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_mode&0o077:p.error('token file must be an owner-only regular file')
            token=f.read(66).decode('ascii').rstrip('\n')
        token_digest(token)
    if a.cmd=='serve':
        if a.pilot!=(a.monitor_spki_sha256 is not None):
            p.error('--pilot and --monitor-spki-sha256 are required together')
        if a.pilot and not (a.acl and a.client_ca and a.security_state and a.witness_approval and a.witness_public_key and a.witness_origin_id and a.resource_guard):
            p.error('pilot requires ACL/2, mTLS, witnessed state and resource guard')
        if not a.acl and len(token)<32:p.error('set ARF_RELEASE_TOKEN or configure --acl')
        if a.acl and token:p.error('unset legacy token when using --acl')
        if a.bind!='127.0.0.1' and (not a.controlled_network or not a.acl):p.error('nonloopback binding requires --controlled-network and --acl; not public-ready')
        from .resource_guard import GuardConfig
        values=dict(max_pending=a.pending_connections,handshake_seconds=a.handshake_seconds,header_seconds=a.header_seconds,
                    response_seconds=a.response_seconds,max_head_bytes=a.max_head_bytes,max_line_bytes=a.max_line_bytes,
                    max_fields=a.max_fields,max_requests=a.max_requests_per_connection)
        if not a.resource_guard and any(v is not None for v in values.values()):p.error('resource limits require --resource-guard')
        config=None
        if a.resource_guard:
            if values['max_pending'] is None:values['max_pending']=max(1,a.max_connections//2)
            config=GuardConfig(**{k:v for k,v in values.items() if v is not None})
        with Server((a.bind,a.port),a.root,token if not a.acl else None,a.cert,a.tls_key,a.max_connections,access_file=a.acl,tcp_nodelay=a.tcp_nodelay,client_ca=a.client_ca,security_state_path=a.security_state,audit_capacity=a.audit_capacity,witness_approval=a.witness_approval,witness_public_key=a.witness_public_key,witness_origin_id=a.witness_origin_id,resource_config=config,pilot_monitor_pin=a.monitor_spki_sha256) as server:
            print(f'HTTPS alpha listening on {server.server_address[0]}:{server.server_address[1]}',flush=True)
            try:server.serve_forever()
            except KeyboardInterrupt:pass
            finally:
                if server.witness is not None:print(json.dumps({'security_audit_process':server.audit_stats()}),flush=True)
                if config is not None:print(json.dumps({'resource_guard_process':server.resource_stats()}),flush=True)
    else:
        if len(token)<32:p.error('set ARF_RELEASE_TOKEN or --token-file')
        trust=None
        if a.trust_policy:
            with open(a.trust_policy,'rb') as f:trust=f.read(MAX_POLICY+1)
        root=public_from_pem(Path(a.root_public_key).read_bytes()) if a.root_public_key else None
        receipt_key=receipt_challenge=receipt_verifier=None
        if not (all(x is None for x in (a.receipt_key,a.receipt_challenge,a.receipt_verifier_public_key)) or all(x is not None for x in (a.receipt_key,a.receipt_challenge,a.receipt_verifier_public_key))):p.error('receipt key, challenge and verifier public key required together')
        if a.receipt_key:
            receipt_key=receipt_private(a.receipt_key)
            receipt_verifier=public_from_pem(Path(a.receipt_verifier_public_key).read_bytes())
            with open(a.receipt_challenge,'rb') as f:raw=f.read(8193)
            if len(raw)>8192:raise ValueError('receipt challenge exceeds bound')
            receipt_challenge=json.loads(raw,object_pairs_hook=_unique)
        result=download(a.origin,token,a.ca,public_from_pem(Path(a.public_key).read_bytes()),a.release_id,a.sha256,a.project,a.version,a.output,a.state,quota=a.cache_mib*1024**2,previous_path=a.previous,whole=a.whole,trust_policy=trust,root_public=root,policy_generation=a.policy_generation,strategy=a.strategy,link_mbps=a.link_mbps,rtt_ms=a.rtt_ms,learn=a.learn,allow_reference=not a.no_reference,receipt_challenge=receipt_challenge,receipt_key=receipt_key,receipt_verifier_public=receipt_verifier,tls_spki_pin=a.tls_spki_sha256,client_cert=a.client_cert,client_key=a.client_key)
        print(json.dumps(result))
def main():
    try:_main()
    except PeerIdentityError:
        print(json.dumps({'error':'TLS_PEER_IDENTITY_MISMATCH'}),file=sys.stderr);raise SystemExit(3) from None
    except ssl.SSLCertVerificationError:
        print(json.dumps({'error':'TLS_CERTIFICATE_VERIFICATION_DENIED'}),file=sys.stderr);raise SystemExit(3) from None
    except IntegrityError:
        print(json.dumps({'error':'INTEGRITY_OR_AUTHORIZATION_DENIED'}),file=sys.stderr);raise SystemExit(3) from None
    except (OSError,ssl.SSLError,http.client.HTTPException,sqlite3.Error):
        print(json.dumps({'error':'IO_OR_TRANSPORT_FAILURE'}),file=sys.stderr);raise SystemExit(4) from None
    except (ValueError,TypeError):
        print(json.dumps({'error':'INVALID_CONFIGURATION'}),file=sys.stderr);raise SystemExit(2) from None
if __name__=='__main__':main()
