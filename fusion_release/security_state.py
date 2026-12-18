"""Trusted local monotonic ACL checkpoint and bounded redacted security journal.

A hash chain detects inconsistent retained records against the local head or
an externally pinned head. It cannot prove an entire trusted DB was not
replaced or rewritten by an attacker controlling the stored anchor.
"""
import os
import sqlite3
import stat
import threading
import time
import json
import re
from contextlib import contextmanager
from pathlib import Path
from .metadata import canonical,digest,hex32,_unique

CODES=frozenset({'ACL_ADVANCED','ACL_UNAVAILABLE','AUTH_DENIED','PEER_DENIED','SCOPE_DENIED',
                 'RATE_LIMITED','TLS_HANDSHAKE_FAILED','REQUEST_REJECTED','HEALTH_UNAVAILABLE'})
ZERO='0'*64
# A canonical security event consists of five small fields; even three
# maximum-width SQLite integers fit comfortably within this record limit.
MAX_EVENT_BYTES=512
MAX_STATE_ROW_BYTES=4096
CHECKPOINT_TABLE_SQL='CREATE TABLE security_checkpoint (id INTEGER PRIMARY KEY CHECK(id=1), mode TEXT NOT NULL, generation INTEGER NOT NULL, fingerprint TEXT, capacity INTEGER NOT NULL, seq INTEGER NOT NULL, head TEXT NOT NULL)'
EVENT_TABLE_SQL='CREATE TABLE security_events (seq INTEGER PRIMARY KEY, event BLOB NOT NULL, digest TEXT NOT NULL)'

# Exactly the bytes emitted by canonical() for the version-1 five-field
# event. No escapes, optional whitespace, alternate key order, duplicate
# fields, leading zeros, floats, negative values, or unknown codes.
_EVENT_V1=re.compile(
    rb'\{"code":"(?:'+b'|'.join(re.escape(code.encode('ascii')) for code in sorted(CODES))+
    rb')","generation":(0|[1-9][0-9]*),"previous":"([0-9a-f]{64})","sequence":(0|[1-9][0-9]*),"time_ns":(?:0|[1-9][0-9]*)\}')


def _private_file(path,create=False):
    flags=os.O_RDWR if create else os.O_RDONLY
    if create:flags|=os.O_CREAT
    fd=os.open(path,flags|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0),0o600)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_mode&0o077:
            raise ValueError('security state must be owner-only regular file')
    finally:os.close(fd)

def verify_snapshot(snapshot,expected_head=None):
    if type(snapshot) is not dict or set(snapshot)!={'schema','mode','generation','capacity','head','events'} or snapshot['schema']!='arf-security-events/1':raise ValueError('audit snapshot schema')
    if snapshot['mode']!='mtls' or type(snapshot['generation']) is not int or snapshot['generation']<0 or type(snapshot['capacity']) is not int or not 1<=snapshot['capacity']<=65536:
        raise ValueError('audit snapshot bounds')
    head=snapshot['head'];events=snapshot['events'];capacity=snapshot['capacity']
    if type(head) is not dict or set(head)!={'sequence','digest'} or type(head['sequence']) is not int or head['sequence']<0 or not hex32(head['digest']):
        raise ValueError('audit head')
    if expected_head is not None and head!=expected_head:raise ValueError('audit external head mismatch')
    if type(events) is not list or len(events)!=min(capacity,head['sequence']):raise ValueError('audit retention count')
    if not events:
        if head!={'sequence':0,'digest':ZERO}:raise ValueError('audit empty head')
        return True
    prev=None;generation=0
    for i,row in enumerate(events):
        if type(row) is not dict or set(row)!={'event','digest'} or not hex32(row['digest']):raise ValueError('audit entry')
        e=row['event']
        if type(e) is not dict or set(e)!={'sequence','time_ns','generation','code','previous'} or type(e['sequence']) is not int or e['sequence']!=head['sequence']-len(events)+i+1 or type(e['time_ns']) is not int or e['time_ns']<0 or type(e['generation']) is not int or not generation<=e['generation']<=snapshot['generation'] or not isinstance(e['code'],str) or e['code'] not in CODES or not hex32(e['previous']):
            raise ValueError('audit event shape/order')
        if e['sequence']==1 and e['previous']!=ZERO:raise ValueError('audit first link')
        if prev is not None and e['previous']!=prev:raise ValueError('audit chain linkage')
        if digest(canonical(e))!=row['digest']:raise ValueError('audit digest')
        prev=row['digest'];generation=e['generation']
    if prev!=head['digest']:raise ValueError('audit head digest')
    return True

@contextmanager
def _bounded_read(db):
    # Restore the connection's pre-existing SQLite limit on all exit paths.
    previous=db.getlimit(sqlite3.SQLITE_LIMIT_LENGTH)
    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,min(previous,MAX_STATE_ROW_BYTES))
    try:yield
    except sqlite3.DataError as exc:
        raise ValueError('audit stored row bounds') from exc
    finally:
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,previous)

def _verify_schema(db):
    expected=[('table','security_checkpoint','security_checkpoint',CHECKPOINT_TABLE_SQL),
              ('table','security_events','security_events',EVENT_TABLE_SQL)]
    rows=db.execute('SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY name LIMIT 3').fetchall()
    if rows!=expected:raise ValueError('unexpected security state schema')

def _checkpoint(db,expected_capacity):
    row=db.execute('SELECT mode,generation,fingerprint,capacity,seq,head FROM security_checkpoint WHERE id=1').fetchone()
    if row is None:raise ValueError('audit checkpoint missing')
    mode,generation,fp,capacity,seq,head=row
    if mode!='mtls' or type(generation) is not int or generation<0 or type(capacity) is not int or not 1<=capacity<=65536 or type(seq) is not int or seq<0 or not hex32(head):
        raise ValueError('audit checkpoint bounds')
    if expected_capacity is not None and capacity!=expected_capacity:
        raise ValueError('audit capacity change requires explicit state migration')
    if (generation==0 and fp is not None) or (generation!=0 and not hex32(fp)):raise ValueError('audit policy checkpoint')
    return row

def _retained_rows(db,retained):
    # Check overflow with one extra row; never decode beyond retention.
    count=0
    for row_seq,raw,dg in db.execute('SELECT seq,event,digest FROM security_events ORDER BY seq LIMIT ?', (retained+1,)):
        if count>=retained:raise ValueError('audit retention count')
        if type(raw) is not bytes or not 0<len(raw)<=MAX_EVENT_BYTES or not hex32(dg):raise ValueError('audit stored record bounds')
        count+=1
        yield row_seq,raw,dg
    if count!=retained:raise ValueError('audit retention count')

def _read(db,expected_capacity=None):
    with _bounded_read(db):
        mode,generation,fp,capacity,seq,head=_checkpoint(db,expected_capacity)
        entries=[]
        for row_seq,raw,dg in _retained_rows(db,min(capacity,seq)):
            event=json.loads(raw,object_pairs_hook=_unique)
            if type(event) is not dict or event.get('sequence')!=row_seq or canonical(event)!=raw:raise ValueError('audit stored record mismatch')
            entries.append({'event':event,'digest':dg})
        out=dict(schema='arf-security-events/1',mode=mode,generation=generation,capacity=capacity,head=dict(sequence=seq,digest=head),events=entries)
        verify_snapshot(out)
        return out

def _verify_witnessed_db(db,expected_capacity,body):
    # Every operation scans the same retained rows under BEGIN IMMEDIATE.
    # Only canonical bytes are accepted, so hashing the stored BLOB is
    # equivalent to hashing the canonical parsed event. No cached verdict,
    # data_version shortcut, or unverified journal prefix.
    if not db.in_transaction:raise ValueError('witness verification requires a transaction')
    from .witness import _check_verified_lineage
    with _bounded_read(db):
        _verify_schema(db)
        mode,generation,fp,capacity,seq,head=_checkpoint(db,expected_capacity)
        retained=min(capacity,seq);expected=seq-retained+1
        anchor_seq=body['checkpoint']['head']['sequence']
        first=None;anchor=None;prev=None;last_generation=0
        for row_seq,raw,dg in _retained_rows(db,retained):
            m=_EVENT_V1.fullmatch(raw)
            if m is None:raise ValueError('audit stored record mismatch')
            gen=int(m[1]);event_seq=int(m[3]);previous=m[2]
            if type(row_seq) is not int or event_seq!=row_seq or event_seq!=expected or not last_generation<=gen<=generation:
                raise ValueError('audit event shape/order')
            if event_seq==1 and previous!=ZERO.encode('ascii'):raise ValueError('audit first link')
            if prev is not None and previous!=prev:raise ValueError('audit chain linkage')
            if digest(raw)!=dg:raise ValueError('audit digest')
            if first is None:first=(event_seq,gen,previous.decode('ascii'),dg)
            if event_seq==anchor_seq:anchor=(event_seq,gen,previous.decode('ascii'),dg)
            prev=dg.encode('ascii');last_generation=gen;expected+=1
        if prev is None:
            if seq!=0 or head!=ZERO:raise ValueError('audit empty head')
        elif prev!=head.encode('ascii'):raise ValueError('audit head digest')
        return _check_verified_lineage(dict(generation=generation,fingerprint=fp),capacity,
                                       dict(sequence=seq,digest=head),first,anchor,last_generation,body)

def _export(db,expected_capacity=None):
    snapshot=_read(db,expected_capacity)
    generation,fingerprint=db.execute('SELECT generation,fingerprint FROM security_checkpoint WHERE id=1').fetchone()
    return dict(schema='arf-security-export/1',policy=dict(generation=generation,fingerprint=fingerprint),journal=snapshot)

def read_export(path):
    _private_file(path)
    db=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=15)
    try:
        db.execute('BEGIN')
        return _export(db)
    finally:db.close()

def read_snapshot(path):
    _private_file(path)
    db=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=15)
    try:
        db.execute('BEGIN')
        return _read(db)
    finally:db.close()

class SecurityState:
    def __init__(self,path,capacity=2048,*,witness=None):
        if type(capacity) is not int or not 1<=capacity<=65536:raise ValueError('audit capacity')
        _private_file(path,create=witness is None)
        self.witness=witness;self.capacity=capacity
        self.lock=threading.Lock();self.db=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=rw',uri=True,timeout=15,check_same_thread=False)
        try:
            self.db.execute('PRAGMA trusted_schema=OFF')
            self.db.execute('PRAGMA journal_mode=WAL')
            self.db.execute('PRAGMA synchronous=FULL')
            self.db.execute('BEGIN IMMEDIATE')
            if self.witness is not None:
                # Never initialize or repair a witnessed schema implicitly.
                _verify_witnessed_db(self.db,self.capacity,self.witness)
            else:
                self.db.execute(CHECKPOINT_TABLE_SQL.replace('CREATE TABLE ', 'CREATE TABLE IF NOT EXISTS ',1))
                self.db.execute(EVENT_TABLE_SQL.replace('CREATE TABLE ', 'CREATE TABLE IF NOT EXISTS ',1))
                self.db.execute('INSERT OR IGNORE INTO security_checkpoint VALUES (1,?,?,?,?,?,?)',('mtls',0,None,capacity,0,ZERO))
                _read(self.db,capacity)
            self.db.commit()
        except BaseException:
            self.db.close();raise
    def close(self):
        with self.lock:self.db.close()
    def _append(self,code,generation):
        if code not in CODES:raise ValueError('unknown security event')
        capacity,seq,prev=self.db.execute('SELECT capacity,seq,head FROM security_checkpoint WHERE id=1').fetchone()
        if not hex32(prev) or type(seq) is not int or seq<0 or seq>=2**63-1:raise ValueError('security journal head')
        seq+=1;e=dict(sequence=seq,time_ns=time.time_ns(),generation=generation,code=code,previous=prev);raw=canonical(e);dg=digest(raw)
        self.db.execute('INSERT INTO security_events VALUES (?,?,?)',(seq,raw,dg))
        self.db.execute('UPDATE security_checkpoint SET seq=?,head=? WHERE id=1',(seq,dg))
        self.db.execute('DELETE FROM security_events WHERE seq<=?',(seq-capacity,))
    def _verify_transaction(self):
        # Validate within the same SQLite transaction as the protected operation.
        if self.witness is not None:
            return _verify_witnessed_db(self.db,self.capacity,self.witness)
    def _room(self):
        if self.witness is None:return True
        seq,capacity=self.db.execute('SELECT seq,capacity FROM security_checkpoint WHERE id=1').fetchone()
        return seq-self.witness['checkpoint']['head']['sequence']<capacity
    def accept_policy(self,generation,fingerprint):
        if type(generation) is not int or not 1<=generation<=2**63-1 or not hex32(fingerprint):raise ValueError('security policy checkpoint bounds')
        if self.witness is not None and self.witness['approved_policy']!=dict(generation=generation,fingerprint=fingerprint):
            raise ValueError('ACL not approved by independent witness')
        with self.lock,self.db:
            self.db.execute('BEGIN IMMEDIATE')
            budget=self._verify_transaction()
            mode,old,fp=self.db.execute('SELECT mode,generation,fingerprint FROM security_checkpoint WHERE id=1').fetchone()
            if mode!='mtls' or generation<old or (generation==old and fp!=fingerprint):raise ValueError('persisted ACL rollback or conflict')
            if generation>old:
                if not self._room():raise ValueError('witness continuation budget exhausted')
                self.db.execute('UPDATE security_checkpoint SET generation=?,fingerprint=? WHERE id=1',(generation,fingerprint))
                self._append('ACL_ADVANCED',generation)
                if budget is not None:budget-=1
            return budget
    def record(self,code):
        if code not in CODES:raise ValueError('unknown security event')
        with self.lock,self.db:
            self.db.execute('BEGIN IMMEDIATE')
            self._verify_transaction()
            generation=self.db.execute('SELECT generation FROM security_checkpoint WHERE id=1').fetchone()[0]
            if not self._room():return False
            self._append(code,generation)
            return True
    def snapshot(self):
        with self.lock,self.db:
            self.db.execute('BEGIN')
            return _read(self.db,self.capacity)
