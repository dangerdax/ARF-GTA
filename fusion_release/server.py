"""Authenticated HTTPS alpha service. No plaintext or insecure TLS mode."""
import hmac
import io
import ipaddress
from pathlib import Path
import json
import os
import re
import ssl
import sqlite3
import socket
import stat
import threading
import time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from .chunks import BLOCK,MAX_ARTIFACT,MAX_REFERENCE
from .access import AccessPolicy,AccessDenied
from .metadata import HEX,hex32
from .tls_identity import live_peer_pin,PeerIdentityError
from .security_state import SecurityState
from .resource_guard import GuardConfig, ResourceGuard, HeadRejected, read_head
from .store import read_manifest,release_path

PATH=re.compile(r'/v1/releases/([a-f0-9]{64})/(manifest|artifact|pack-fixed|pack-cdc|pack-whole|pack-reference|pack-segments)\Z')
RANGE=re.compile(r'bytes=(\d{0,20})-(\d{0,20})\Z')

def parse_range(value,size):
    if value is None:return 0,size-1,False
    match=RANGE.fullmatch(value)
    if not match:raise ValueError('only one byte range supported')
    a,b=match.groups()
    if not a:
        if not b or int(b)<=0:raise ValueError('invalid suffix')
        return max(0,size-int(b)),size-1,True
    start=int(a);end=min(size-1,int(b)) if b else size-1
    if start>=size or end<start:raise ValueError('unsatisfiable range')
    return start,end,True

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    server_version='ARF-Fusion-Alpha'
    def log_message(self,*_):pass
    def setup(self):
        self.request.settimeout(self.server.timeout_seconds)
        if self.server.tcp_nodelay:self.request.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        super().setup()
    def handle_one_request(self):
        guard=self.server.resource_guard
        if guard is None:return super().handle_one_request()
        lease=guard.lookup(self.connection)
        if lease is None or not guard.begin_headers(lease):self.close_connection=True;return
        try:
            head=read_head(self.rfile,guard.config)
            if head is None:self.close_connection=True;return
            if not guard.begin_response(lease):self.close_connection=True;return
            self.raw_requestline,raw_headers=head
            original=self.rfile
            # Only parse the validated bounded head, never buffered trailing data.
            self.rfile=io.BytesIO(raw_headers)
            try:parsed=self.parse_request()
            finally:self.rfile=original
            if not parsed:self.close_connection=True;return
            if lease.requests>=guard.config.max_requests:self.close_connection=True
            if not guard.live(lease):self.close_connection=True;return
            self.do_GET()
            self.wfile.flush()
        except HeadRejected as exc:
            guard.reject_head(exc.status)
            self.close_connection=True
            if guard.live(lease):
                self.request_version='HTTP/1.1';self.command='GET';self.requestline=''
                try:self.empty(exc.status)
                except OSError:pass
        except OSError:
            self.close_connection=True
        finally:
            if not guard.live(lease):self.close_connection=True
    def end_headers(self):
        if self.server.resource_guard is not None and self.close_connection and not any(
            h.lower().startswith(b'connection:') for h in getattr(self,'_headers_buffer',[])):
            self.send_header('Connection','close')
        super().end_headers()
    def empty(self,status,headers=None):
        self.send_response(status)
        for k,v in (headers or {}).items():self.send_header(k,v)
        self.send_header('Content-Length','0')
        self.send_header('Connection','close')
        self.end_headers();self.close_connection=True
    def reject(self,status,code,headers=None):
        if not self.server.security_event(code):status=503;headers=None
        self.empty(status,headers)
    def pilot_status(self):
        # No bearer, identity, path, or release data in diagnostics. Only a
        # separately pinned TLS client on local-origin connections can read.
        pin=self.server.pilot_monitor_pin
        if pin is None or not ipaddress.ip_address(self.client_address[0]).is_loopback:
            self.empty(404);return
        try:peer=live_peer_pin(self.connection)
        except PeerIdentityError:self.empty(404);return
        if not hmac.compare_digest(peer,pin):self.empty(404);return
        snapshot=self.server.pilot_status()
        data=json.dumps(snapshot,separators=(',',':'),sort_keys=True).encode('ascii')
        self.send_response(200 if snapshot['ready'] else 503)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Connection','close')
        self.end_headers();self.close_connection=True;self.wfile.write(data)
    def do_GET(self):
        if self.path=='/statusz':self.pilot_status();return
        if self.server.audit_failed:self.empty(503);return
        if self.path=='/healthz':
            if not ipaddress.ip_address(self.client_address[0]).is_loopback:self.empty(404);return
            ready,_=self.server.readiness()
            if not ready:self.reject(503,'HEALTH_UNAVAILABLE');return
            self.empty(200);return
        auth=self.headers.get('Authorization','')
        if len(self.headers.get_all('Authorization',[]))!=1:
            self.reject(401,'AUTH_DENIED',{'WWW-Authenticate':'Bearer'});return
        if self.headers.get('Transfer-Encoding') or self.headers.get('Content-Length','0')!='0':
            self.reject(400,'REQUEST_REJECTED');return
        match=PATH.fullmatch(self.path)
        if not match:self.reject(404,'REQUEST_REJECTED');return
        release_id,kind=match.groups()
        if self.server.access is not None:
            try:
                peer=None
                if self.server.require_mtls:
                    try:peer=live_peer_pin(self.connection)
                    except PeerIdentityError:raise AccessDenied(401,'PEER_DENIED') from None
                with self.server.access.admit(auth,release_id,peer) as grant:
                    if self.server.audit_failed:self.empty(503);return
                    self.release_grant=grant
                    self.serve_release(release_id,kind)
            except AccessDenied as exc:
                headers={'WWW-Authenticate':'Bearer'} if exc.status==401 else ({'Retry-After':'1'} if exc.status==429 else {})
                self.reject(exc.status,exc.code,headers)
        else:
            if not auth.isascii() or not hmac.compare_digest(auth,'Bearer '+self.server.token):
                self.empty(401,{'WWW-Authenticate':'Bearer'});return
            self.serve_release(release_id,kind)
    def serve_release(self,release_id,kind):
        try:
            envelope=read_manifest(self.server.root,release_id)
            m=json.loads(envelope)['signed'];pin=m['sha256'];size=m['size']
            if not hex32(pin) or type(size) is not int or not 0<size<=MAX_ARTIFACT:raise ValueError('invalid stored metadata')
        except FileNotFoundError:self.empty(404);return
        except (OSError,KeyError,TypeError,ValueError,RecursionError):self.empty(503);return
        if kind=='manifest':
            self.send_response(200)
            self.send_header('Content-Type','application/json')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(envelope)))
            self.end_headers();self.wfile.write(envelope);return
        filename='artifact'
        if kind=='pack-reference':
            try:
                if m.get('schema')!='arf-release/3':raise KeyError('version')
                info=m['reference'];pin=info['sha256'];size=info['size']
                if not hex32(pin) or type(size) is not int or not 0<size<m['size']<=MAX_REFERENCE:raise ValueError('invalid reference')
                filename=kind
            except KeyError:self.empty(404);return
            except (ValueError,TypeError):self.empty(503);return
            # Conditional frame requires an explicit exact encoded-body pin.
            if self.headers.get('If-Match')!='"'+pin+'"':self.empty(412);return
            if self.headers.get('Range') is not None:self.empty(416,{'Content-Range':f'bytes */{size}'});return
        elif kind=='pack-segments':
            try:
                if m.get('schema') not in ('arf-release/4','arf-release/5'):raise KeyError('version')
                info=m['segments'];pin=info['sha256'];size=info['size'];base=info['base_release']
                if not hex32(pin) or not hex32(base) or type(size) is not int or not 0<size<m['size']:raise ValueError('invalid segments')
                # Target and base checked against the SAME admitted ACL snapshot.
                if self.server.access is None or base not in self.release_grant.releases:self.reject(404,'SCOPE_DENIED');return
                if self.headers.get('If-Match')!='"'+pin+'"':self.empty(412);return
                if self.headers.get('Range') is None:self.empty(416,{'Content-Range':f'bytes */{size}'});return
                filename=kind
            except KeyError:self.empty(404);return
            except (ValueError,TypeError):self.empty(503);return
        elif kind.startswith('pack-'):
            try:
                if m.get('schema') not in ('arf-release/2','arf-release/3','arf-release/4','arf-release/5'):raise KeyError('version')
                info=m['encodings'][kind[5:]];pin=info['sha256'];size=info['size']
                if not hex32(pin) or type(size) is not int or not 0<size<m['size']:raise ValueError('invalid representation')
                filename=kind
            except KeyError:self.empty(404);return
            except (ValueError,TypeError):self.empty(503);return
        if self.headers.get('If-Match') not in (None,'"'+pin+'"'):
            self.empty(412);return
        try:
            start,end,partial=parse_range(self.headers.get('Range'),size)
        except ValueError:
            self.empty(416,{'Content-Range':f'bytes */{size}'});return
        try:
            path=release_path(self.server.root,release_id)/filename
            fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0))
            f=os.fdopen(fd,'rb')
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_size!=size:
                f.close();self.empty(503);return
        except OSError:self.empty(503);return
        with f:
            count=end-start+1;f.seek(start)
            self.send_response(206 if partial else 200)
            self.send_header('Content-Type','application/octet-stream')
            self.send_header('Accept-Ranges','bytes')
            self.send_header('ETag','"'+pin+'"')
            self.send_header('Cache-Control','private, no-transform')
            self.send_header('Content-Length',str(count))
            if partial:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
            self.end_headers()
            while count:
                data=f.read(min(BLOCK,count))
                if not data:self.close_connection=True;return
                self.wfile.write(data);count-=len(data)

class Server(ThreadingHTTPServer):
    daemon_threads=True
    request_queue_size=32
    def __init__(self,addr,root,token,cert,key,max_connections=16,timeout_seconds=15,*,access_file=None,tcp_nodelay=False,client_ca=None,security_state_path=None,audit_capacity=2048,witness_approval=None,witness_public_key=None,witness_origin_id=None,resource_config=None,pilot_monitor_pin=None):
        if access_file is not None and token is not None:raise ValueError('choose ACL or legacy token, never both')
        if access_file is None and (not isinstance(token,str) or len(token)<32 or len(token)>512 or not token.isascii() or not token.isprintable()):
            raise ValueError('operator token must be printable ASCII, length 32–512')
        if not 1<=max_connections<=128 or not 1<=timeout_seconds<=120:raise ValueError('connection limits')
        if (client_ca is None)!=(security_state_path is None) or (client_ca is not None and access_file is None):
            raise ValueError('mutual TLS requires ACL/2, client CA and durable security state')
        witness_args=(witness_approval,witness_public_key,witness_origin_id)
        if any(x is not None for x in witness_args) and (client_ca is None or any(x is None for x in witness_args)):
            raise ValueError('witness requires hardened mTLS and complete enrollment')
        witness=None
        if witness_approval is not None:
            from .witness import open_witness
            witness=open_witness(*witness_args)
        if resource_config is not None and (not isinstance(resource_config,GuardConfig) or resource_config.max_pending>max_connections):
            raise ValueError('invalid resource guard configuration')
        if pilot_monitor_pin is not None and (not hex32(pilot_monitor_pin) or witness is None or resource_config is None):
            raise ValueError('pilot profile requires pinned monitor, witnessed mTLS and resource guard')
        if pilot_monitor_pin is not None:
            # Pilot trust paths are provisioned by the operator. Never start
            # with a shared key, permissive ACL or unowned state directory.
            for path in (key,access_file,security_state_path):
                st=Path(path).lstat()
                if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid() or st.st_nlink!=1 or st.st_mode&0o077:
                    raise ValueError('pilot key, ACL and state must be private operator-owned regular files')
            directory=Path(security_state_path).parent
            st=directory.stat()
            if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.geteuid() or st.st_mode&0o077:
                raise ValueError('pilot state directory must be private and operator-owned')
            if not Path(root).is_dir() or not os.access(root,os.R_OK|os.X_OK):
                raise ValueError('pilot release root unavailable')
        self.pilot_monitor_pin=pilot_monitor_pin
        self.started_at=time.monotonic()
        self.resource_guard=None
        self.witness=witness
        self.audit_observed=0;self.audit_persisted=0;self.audit_suppressed=0;self.audit_last={}
        self.root=root;self.token=token;self.timeout_seconds=timeout_seconds;self.tcp_nodelay=bool(tcp_nodelay)
        self.require_mtls=client_ca is not None;self.security_state=None;self.audit_failed=False;self.audit_failures=0;self.audit_lock=threading.Lock()
        try:
            if self.require_mtls:self.security_state=SecurityState(security_state_path,audit_capacity,witness=witness)
            self.access=AccessPolicy(access_file,require_mtls=self.require_mtls,security_state=self.security_state) if access_file is not None else None
            self.request_queue_size=min(256,max(32,max_connections*2))
            self.semaphore=threading.BoundedSemaphore(max_connections)
            self.context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.context.minimum_version=ssl.TLSVersion.TLSv1_2
            self.context.load_cert_chain(cert,key)
            if self.require_mtls:
                self.context.load_verify_locations(cafile=client_ca)
                self.context.verify_mode=ssl.CERT_REQUIRED
                # Require a new certificate-authenticated handshake on fresh sockets.
                self.context.options|=ssl.OP_NO_TICKET
                self.context.num_tickets=0
            super().__init__(addr,Handler)
            if resource_config is not None:
                try:self.resource_guard=ResourceGuard(resource_config,max_connections)
                except BaseException:super().server_close();raise
        except BaseException:
            if self.security_state is not None:self.security_state.close()
            raise
    def security_event(self,code):
        if self.security_state is None:return True
        with self.audit_lock:
            if self.audit_failed:return False
            try:
                self.audit_observed+=1
                # Witnessed logs are sampled; never erase the independently approved floor.
                now=time.monotonic()
                if self.witness is not None and now-self.audit_last.get(code,float('-inf'))<1.0:
                    self.audit_suppressed+=1;return True
                persisted=self.security_state.record(code)
                if persisted:
                    self.audit_persisted+=1
                    if self.witness is not None:self.audit_last[code]=now
                else:
                    self.audit_suppressed+=1
                    if self.witness is not None:self.audit_last[code]=now
                return True
            except (sqlite3.Error,ValueError,OSError,TypeError,RecursionError):
                self.audit_failures+=1;self.audit_failed=True;return False
    def readiness(self):
        if self.audit_failed:return False,None
        try:
            remaining=self.access.check() if self.access is not None else None
            if not Path(self.root).is_dir() or not os.access(self.root,os.R_OK|os.X_OK):
                raise OSError('release root unavailable')
        except (OSError,ValueError,TypeError,RecursionError,sqlite3.Error):return False,None
        return not self.audit_failed,remaining if not self.audit_failed else None
    def pilot_status(self):
        ready,remaining=self.readiness()
        if type(remaining) is not int or not 0<=remaining<=65536:ready,remaining=False,None
        return dict(schema='arf-pilot-status/1',ready=ready,
                    remaining_witness_events=remaining,
                    uptime_seconds=max(0,int(time.monotonic()-self.started_at)),
                    audit=self.audit_stats(),resources=self.resource_stats())
    def audit_stats(self):
        with self.audit_lock:
            return dict(observed=self.audit_observed,persisted=self.audit_persisted,
                        suppressed=self.audit_suppressed,storage_failures=self.audit_failures)
    def resource_stats(self):
        return self.resource_guard.stats() if self.resource_guard is not None else None
    def server_close(self):
        try:
            if self.resource_guard is not None:self.resource_guard.close()
            super().server_close()
        finally:
            if self.security_state is not None:
                with self.audit_lock:
                    self.security_state.close();self.security_state=None;self.audit_failed=True
    def process_request(self,request,client_address):
        guard=self.resource_guard
        if not self.semaphore.acquire(blocking=False):
            if guard is not None:guard.note_total()
            self.shutdown_request(request);return
        lease=None
        try:
            if guard is not None:
                lease=guard.admit(request)
                if lease is None:
                    self.shutdown_request(request);self.semaphore.release();return
            super().process_request(request,client_address)
        except BaseException:
            if lease is not None:guard.release(lease)
            self.semaphore.release();raise
    def process_request_thread(self,request,client_address):
        guard=self.resource_guard;lease=guard.lookup(request) if guard is not None else None
        wrapped=None
        try:
            request.settimeout(self.timeout_seconds)
            try:
                if guard is None:wrapped=self.context.wrap_socket(request,server_side=True)
                else:
                    if lease is None:return
                    wrapped=self.context.wrap_socket(request,server_side=True,do_handshake_on_connect=False)
                    if not guard.replace_socket(lease,wrapped):return
                    wrapped.do_handshake()
                    if not guard.begin_headers(lease):return
            except (OSError,ssl.SSLError):
                self.security_event('TLS_HANDSHAKE_FAILED');return
            super().process_request_thread(wrapped,client_address)
        finally:
            # Idempotent cleanup even if wrap detached the original socket or
            # a phase deadline interrupted the handshake.
            try:self.shutdown_request(wrapped if wrapped is not None else request)
            finally:
                if lease is not None:guard.release(lease)
                self.semaphore.release()
    def handle_error(self,request,client_address):
        # Avoid reflecting untrusted paths, secrets, or tracebacks in server logs.
        pass
