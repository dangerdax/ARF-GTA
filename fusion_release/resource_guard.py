"""Opt-in resource leases and a deliberately narrow HTTP/1.1 GET profile."""
from dataclasses import dataclass
import math
import re
import socket
import threading
import time

@dataclass(frozen=True)
class GuardConfig:
    max_pending:int=8
    handshake_seconds:float=5.0
    header_seconds:float=5.0
    response_seconds:float=120.0
    max_head_bytes:int=16384
    max_line_bytes:int=4096
    max_fields:int=64
    max_requests:int=64

    def __post_init__(self):
        for n,lo,hi in ((self.max_pending,1,128),(self.max_head_bytes,512,65536),
                        (self.max_line_bytes,128,8192),(self.max_fields,1,100),(self.max_requests,1,4096)):
            if type(n) is not int or not lo<=n<=hi:raise ValueError('resource guard integer bound')
        if self.max_line_bytes>self.max_head_bytes:raise ValueError('resource guard line exceeds head')
        for n,hi in ((self.handshake_seconds,120),(self.header_seconds,120),(self.response_seconds,86400)):
            if type(n) not in (float,int) or not math.isfinite(n) or not .1<=n<=hi:raise ValueError('resource guard deadline bound')

class HeadRejected(ValueError):
    def __init__(self,status):
        self.status=status
        super().__init__('bounded request rejected')

_REQUEST=re.compile(rb'GET /(?!/)[\x21-\x7e]* HTTP/1\.1\r\n\Z')
_FIELD=re.compile(rb"([!#$%&'*+.^_`|~0-9A-Za-z-]+):([\x09\x20-\x7e]*)\r\n\Z")

def read_head(stream,config):
    """Read only one bounded head. Return raw request-line and header bytes."""
    total=0
    def line(allow_eof=False):
        nonlocal total
        remaining=min(config.max_line_bytes,config.max_head_bytes-total)
        if remaining<=0:raise HeadRejected(431)
        raw=stream.readline(remaining+1)
        if not raw and allow_eof:return raw
        total+=len(raw)
        if len(raw)>remaining:raise HeadRejected(431)
        if not raw.endswith(b'\r\n'):raise HeadRejected(400)
        return raw
    request=line(True)
    if not request:return None
    if not _REQUEST.fullmatch(request):raise HeadRejected(400)
    fields={}
    parts=[]
    while True:
        raw=line();parts.append(raw)
        if raw==b'\r\n':break
        if len(fields)>=config.max_fields:raise HeadRejected(431)
        m=_FIELD.fullmatch(raw)
        if m is None:raise HeadRejected(400)
        name=m[1].lower();value=m[2].strip(b' \t')
        if name in fields:raise HeadRejected(400)
        fields[name]=value
    if not fields.get(b'host') or b'transfer-encoding' in fields or b'expect' in fields or fields.get(b'content-length',b'0')!=b'0':
        raise HeadRejected(400)
    return request,b''.join(parts)

@dataclass(eq=False)
class Lease:
    sock:object
    phase:str
    deadline:float
    requests:int=0
    expired:bool=False

class ResourceGuard:
    """Bounded state, centralized socket-shutdown watchdog. No per-request timer."""
    def __init__(self,config,max_connections):
        if not isinstance(config,GuardConfig) or type(max_connections) is not int or not config.max_pending<=max_connections<=128:
            raise ValueError('resource pending cap exceeds worker cap')
        self.config=config;self.max_connections=max_connections
        self.cv=threading.Condition();self.leases={};self.pending=0;self.stopping=False
        self.counts=dict(accepted=0,finished=0,rejected_total=0,rejected_pending=0,
            handshake_deadlines=0,header_deadlines=0,response_deadlines=0,
            malformed_heads=0,oversize_heads=0,requests=0,max_active=0,max_pending=0)
        self.worker=threading.Thread(target=self._watch,name='arf-resource-watchdog',daemon=True)
        self.worker.start()

    @staticmethod
    def _interrupt(sock):
        # shutdown interrupts blocked I/O but the handler owns close and fd lifetime.
        try:socket.socket.shutdown(sock,socket.SHUT_RDWR)
        except OSError:pass

    def _expire(self,lease,now):
        if lease.expired:return True
        if now<lease.deadline:return False
        lease.expired=True
        self.counts[{'handshake':'handshake_deadlines','headers':'header_deadlines','response':'response_deadlines'}[lease.phase]]+=1
        self._interrupt(lease.sock)
        return True

    def note_total(self):
        with self.cv:self.counts['rejected_total']+=1

    def admit(self,sock):
        with self.cv:
            if self.stopping or len(self.leases)>=self.max_connections:
                self.counts['rejected_total']+=1;return None
            if self.pending>=self.config.max_pending:
                self.counts['rejected_pending']+=1;return None
            lease=Lease(sock,'handshake',time.monotonic()+self.config.handshake_seconds)
            self.leases[sock]=lease;self.pending+=1;self.counts['accepted']+=1
            self.counts['max_active']=max(self.counts['max_active'],len(self.leases))
            self.counts['max_pending']=max(self.counts['max_pending'],self.pending)
            self.cv.notify()
            return lease

    def lookup(self,sock):
        with self.cv:return self.leases.get(sock)

    def replace_socket(self,lease,wrapped):
        with self.cv:
            if self.leases.get(lease.sock) is not lease:raise RuntimeError('resource lease missing')
            del self.leases[lease.sock];lease.sock=wrapped;self.leases[wrapped]=lease
            if self.stopping or self._expire(lease,time.monotonic()):
                self._interrupt(wrapped);return False
            return True

    def begin_headers(self,lease):
        with self.cv:
            now=time.monotonic()
            if self.stopping or self.leases.get(lease.sock) is not lease or self._expire(lease,now):return False
            if lease.phase=='headers':return True # never extend the same deadline
            if lease.phase=='response':
                if lease.requests>=self.config.max_requests:return False
                if self.pending>=self.config.max_pending:
                    self.counts['rejected_pending']+=1;return False
                self.pending+=1
                self.counts['max_pending']=max(self.counts['max_pending'],self.pending)
            lease.phase='headers';lease.deadline=now+self.config.header_seconds
            self.cv.notify();return True

    def begin_response(self,lease):
        with self.cv:
            now=time.monotonic()
            if self.stopping or self.leases.get(lease.sock) is not lease or lease.phase!='headers' or self._expire(lease,now):return False
            self.pending-=1;lease.phase='response';lease.deadline=now+self.config.response_seconds
            lease.requests+=1;self.counts['requests']+=1;self.cv.notify();return True

    def live(self,lease):
        with self.cv:return not self.stopping and self.leases.get(lease.sock) is lease and not self._expire(lease,time.monotonic())

    def reject_head(self,status):
        with self.cv:self.counts['oversize_heads' if status==431 else 'malformed_heads']+=1

    def release(self,lease):
        with self.cv:
            if self.leases.get(lease.sock) is not lease:return
            del self.leases[lease.sock]
            if lease.phase!='response':self.pending-=1
            self.counts['finished']+=1;self.cv.notify()

    def stats(self):
        with self.cv:return dict(self.counts,active=len(self.leases),pending=self.pending)

    def _watch(self):
        with self.cv:
            while not self.stopping:
                now=time.monotonic()
                for lease in list(self.leases.values()):self._expire(lease,now)
                deadlines=[l.deadline for l in self.leases.values() if not l.expired]
                self.cv.wait(timeout=max(0,min(deadlines)-time.monotonic()) if deadlines else None)

    def close(self):
        with self.cv:
            self.stopping=True
            for lease in self.leases.values():self._interrupt(lease.sock)
            self.cv.notify_all()
        self.worker.join(timeout=2)
