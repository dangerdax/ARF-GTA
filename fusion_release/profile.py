"""Local advisory measurements; never an authorization or integrity input."""
from contextlib import nullcontext
import hashlib
import math
import sqlite3
import time
from dataclasses import dataclass
from .chunks import BLOCK
from .policy import CPU_REBUILD, CPU_DECODE

TTL=24*3600
LIMIT=32
MIN_BODY=256*1024

@dataclass
class Measurements:
    body_bytes:int=0
    body_ns:int=0
    header_ns:int=0
    responses:int=0
    rebuild_bytes:int=0
    rebuild_ns:int=0
    decode_bytes:int=0
    decode_ns:int=0
    manifest_header_ns:int=0

    def observe(self,body,elapsed,headers):
        if body>=MIN_BODY and elapsed>0:
            self.body_bytes+=body;self.body_ns+=elapsed
        self.header_ns+=headers;self.responses+=1

    def values(self):
        def rate(n,ns,lower,upper):
            return max(lower,min(upper,n*1e9/ns)) if n>=MIN_BODY and ns>0 else None
        body=rate(self.body_bytes,self.body_ns,.1e6/8,100000e6/8)
        return (body*8/1e6 if body is not None else None,
                max(0,min(5000,self.header_ns/self.responses/1e6)) if self.responses else None,
                rate(self.rebuild_bytes,self.rebuild_ns,1*BLOCK,4000*BLOCK),
                rate(self.decode_bytes,self.decode_ns,1*BLOCK,4000*BLOCK))

    def extended_values(self):
        return (*self.values(),max(0,min(5000,self.manifest_header_ns/1e6)) if self.manifest_header_ns>0 else None)

def scope(host,port,authority):
    return hashlib.sha256(repr((host.lower(),port,authority)).encode()).hexdigest()

class Profiles:
    """Bounded per-origin, per-trust-authority local SQLite hints.

    Each measurement has its own age. No credentials, URLs or release contents
    are stored. Read/write errors are harmless and never relax verification.
    """
    def __init__(self,db):
        self.db=db
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS delivery_profile (scope TEXT NOT NULL, metric INTEGER NOT NULL, value REAL NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(scope,metric))')

    def load(self,key,now=None,*,extended=False):
        now=int(time.time()) if now is None else now
        vals=[None]*(5 if extended else 4)
        bounds=((.1,100000),(0,5000),(BLOCK,4000*BLOCK),(BLOCK,4000*BLOCK),(0,5000))
        for i,value,updated in self.db.execute('SELECT metric,value,updated FROM delivery_profile WHERE scope=?',(key,)):
            if type(i) is int and 0<=i<len(vals) and isinstance(value,(int,float)) and math.isfinite(value) and bounds[i][0]<=value<=bounds[i][1] and type(updated) is int and 0<=now-updated<=TTL:
                vals[i]=value
        return vals

    def save(self,key,measurement,now=None,*,reset_network=False,commit=True):
        now=int(time.time()) if now is None else now
        with (self.db if commit else nullcontext()):
            old=self.load(key,now,extended=True)
            if reset_network:
                self.db.execute('DELETE FROM delivery_profile WHERE scope=? AND metric IN (0,1,4)',(key,))
                for i in (0,1,4):old[i]=None
            for i,value in enumerate(measurement.extended_values()):
                if value is None:continue
                # Emphasize newest observation to accommodate network changes.
                # When a qualified observation changes by >=4x, retain the new
                # sample directly; arithmetic smoothing would keep a stale fast rate.
                abrupt=i==0 and old[i] is not None and max(value,old[i])>=4*min(value,old[i])
                value=value if old[i] is None or abrupt else .75*value+.25*old[i]
                self.db.execute('INSERT INTO delivery_profile VALUES (?,?,?,?) ON CONFLICT(scope,metric) DO UPDATE SET value=excluded.value,updated=excluded.updated',(key,i,value,now))
            self.db.execute('DELETE FROM delivery_profile WHERE updated<? OR updated>?',(now-TTL,now))
            self.db.execute('DELETE FROM delivery_profile WHERE scope NOT IN (SELECT scope FROM delivery_profile GROUP BY scope ORDER BY MAX(updated) DESC,scope LIMIT ?)',(LIMIT,))

def inputs(values,link,rtt):
    body,latency,rebuild,decode=values[:4]
    return (link if body is None else body,rtt if latency is None else latency,
            CPU_REBUILD if rebuild is None else rebuild,CPU_DECODE if decode is None else decode)

def link_discontinuity(values,manifest_ns):
    # Compare like phase with like phase. A handshake / service change is
    # evidence of uncertainty, not a basis for estimating payload throughput.
    previous=values[4] if len(values)>4 else None
    current=manifest_ns/1e6
    if previous is None or manifest_ns<=0:return False
    return abs(current-previous)>=30 and max(current,previous)>=3*max(1,min(current,previous))

def guarded_inputs(values,link,rtt,manifest_ns,*,indexed):
    changed=link_discontinuity(values,manifest_ns)
    used=list(values[:4])
    if changed or not indexed:used=[None]*4
    return inputs(used,link,rtt),used,changed

def describe(values,actual,measurement):
    return {'source':'verified-prior-transfer' if any(v is not None for v in values) else 'configured-priors',
            'used_measured_metrics':[name for name,v in zip(('body_rate','header_delay','rebuild_rate','decode_rate'),values) if v is not None],
            'link_mbps':actual[0],'request_header_ms':actual[1],
            'rebuild_mib_s':actual[2]/BLOCK,'decode_mib_s':actual[3]/BLOCK,
            'observed':{'qualified_body_bytes':measurement.body_bytes,'body_ns':measurement.body_ns,
                        'responses':measurement.responses,'header_ns':measurement.header_ns,
                        'rebuild_bytes':measurement.rebuild_bytes,'rebuild_ns':measurement.rebuild_ns,
                        'decode_bytes':measurement.decode_bytes,'decode_ns':measurement.decode_ns,
                        'manifest_header_ns':measurement.manifest_header_ns}}
