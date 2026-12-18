"""Bounded local content cache and monotonic acceptance record.

The client state directory is a trusted local security boundary. This is not
a hardened multi-tenant filesystem service. Every reused chunk is rehashed.
"""
import os
from contextlib import nullcontext
import json
import sqlite3
import stat
import tempfile
import time
from pathlib import Path
from .chunks import BLOCK,MIN,MAX,MAX_RECORDS,MAX_ARTIFACT,sha
from .metadata import hex32,IntegrityError,canonical
from .store import fsync_dir

class State:
    def __init__(self,root,quota):
        if type(quota) is not int or not 0<=quota<=50*1024**3:raise ValueError('cache quota bound')
        self.root=Path(root);self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.objects=self.root/'objects';self.objects.mkdir(mode=0o700,exist_ok=True)
        if self.root.is_symlink() or self.objects.is_symlink():raise ValueError('state directory must be local')
        self.quota=quota
        self.db=sqlite3.connect(self.root/'state.sqlite',timeout=15)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('CREATE TABLE IF NOT EXISTS chunks (digest TEXT PRIMARY KEY, size INTEGER NOT NULL, used INTEGER NOT NULL)')
        self.db.execute('CREATE TABLE IF NOT EXISTS highest (project TEXT PRIMARY KEY, version INTEGER NOT NULL, digest TEXT NOT NULL)')
        self.db.execute('CREATE TABLE IF NOT EXISTS trust_highest (authority TEXT PRIMARY KEY, generation INTEGER NOT NULL, digest TEXT NOT NULL)')
        self.db.execute('CREATE TABLE IF NOT EXISTS trust_mode (project TEXT PRIMARY KEY, authority TEXT NOT NULL)')
        self.db.execute('CREATE TABLE IF NOT EXISTS prior_inventory (singleton INTEGER PRIMARY KEY CHECK(singleton=1), authority TEXT NOT NULL, target TEXT NOT NULL, size INTEGER NOT NULL, layouts BLOB NOT NULL)')
        self.db.commit()
        self.db.execute('BEGIN IMMEDIATE')
        try:
            # Recover after a killed write: orphan temp files are not authority.
            for p in self.objects.iterdir():
                if p.is_symlink() or not hex32(p.name):
                    if p.is_file() or p.is_symlink():p.unlink()
                    continue
                st=p.stat()
                if not p.is_file() or not 0<st.st_size<=MAX:
                    if p.is_file():p.unlink()
                    continue
                self.db.execute('INSERT OR IGNORE INTO chunks VALUES (?,?,?)',(p.name,st.st_size,st.st_mtime_ns))
            for (ident,) in self.db.execute('SELECT digest FROM chunks').fetchall():
                if not hex32(ident) or not (self.objects/ident).is_file():self.db.execute('DELETE FROM chunks WHERE digest=?',(ident,))
            self._evict(0)
            self.db.commit()
        except BaseException:self.db.rollback();raise
    def close(self):self.db.close()
    def _evict(self,extra):
        total=self.db.execute('SELECT COALESCE(SUM(size),0) FROM chunks').fetchone()[0]
        if total+extra<=self.quota:return
        for ident,n in self.db.execute('SELECT digest,size FROM chunks ORDER BY used,digest').fetchall():
            if total+extra<=self.quota:break
            (self.objects/ident).unlink(missing_ok=True)
            self.db.execute('DELETE FROM chunks WHERE digest=?',(ident,));total-=n
    def get(self,ident,n):
        if not hex32(ident) or not 0<n<=MAX:raise ValueError('invalid cache key')
        try:
            fd=os.open(self.objects/ident,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0))
            with os.fdopen(fd,'rb') as f:
                st=os.fstat(f.fileno())
                if not stat.S_ISREG(st.st_mode) or st.st_size!=n:return None
                data=f.read(n+1)
            if len(data)!=n or sha(data)!=ident:return None
            # Best-effort LRU; avoid fsync for every hit.
            with self.db:self.db.execute('UPDATE chunks SET used=? WHERE digest=?',(time.time_ns(),ident))
            return data
        except OSError:return None
    def has(self,ident,n):
        try:
            st=(self.objects/ident).lstat()
            return stat.S_ISREG(st.st_mode) and st.st_size==n
        except OSError:return False
    def put(self,ident,data):
        if not hex32(ident) or not 0<len(data)<=MAX or sha(data)!=ident:raise IntegrityError('refusing unverified cache data')
        if len(data)>self.quota:return
        self.db.execute('BEGIN IMMEDIATE');tmp=None
        try:
            # Replace corrupt entries as well as absent ones.
            self.db.execute('DELETE FROM chunks WHERE digest=?',(ident,))
            (self.objects/ident).unlink(missing_ok=True)
            self._evict(len(data))
            fd,name=tempfile.mkstemp(prefix='.tmp-',dir=self.objects);tmp=Path(name)
            with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
            os.replace(tmp,self.objects/ident);tmp=None;fsync_dir(self.objects)
            self.db.execute('INSERT INTO chunks VALUES (?,?,?)',(ident,len(data),time.time_ns()))
            self.db.commit()
        except BaseException:
            self.db.rollback()
            if tmp is not None:tmp.unlink(missing_ok=True)
            raise
    def save_inventory(self,authority,target,size,layouts,*,commit=True):
        # One advisory previous-artifact inventory per state directory; not an
        # authority or a substitute for chunk/final verification. Bound storage.
        raw=canonical(layouts)
        if len(raw)>16*1024**2:return
        with (self.db if commit else nullcontext()):
            self.db.execute('INSERT INTO prior_inventory VALUES (1,?,?,?,?) ON CONFLICT(singleton) DO UPDATE SET authority=excluded.authority,target=excluded.target,size=excluded.size,layouts=excluded.layouts',
                            (authority,str(Path(target).absolute()),size,raw))
    def prior_inventory(self,authority,target,previous_size):
        try:
            row=self.db.execute('SELECT size,layouts FROM prior_inventory WHERE singleton=1 AND authority=? AND target=?',(authority,str(Path(target).absolute()))).fetchone()
            if row is None or row[0]!=previous_size or not 0<row[0]<=MAX_ARTIFACT or not isinstance(row[1],bytes) or len(row[1])>16*1024**2:return None
            layouts=json.loads(row[1]);size=row[0]
            if type(layouts) is not dict or set(layouts)!={'fixed','cdc'}:return None
            for method,rows in layouts.items():
                if type(rows) is not list or not 0<len(rows)<=MAX_RECORDS:return None
                offset=0
                for i,item in enumerate(rows):
                    if type(item) is not list or len(item)!=3:return None
                    off,n,h=item
                    if type(off) is not int or off!=offset or type(n) is not int or not 0<n<=MAX or not hex32(h):return None
                    if method=='fixed' and (n>BLOCK or (i+1<len(rows) and n!=BLOCK)):return None
                    if method=='cdc' and i+1<len(rows) and n<MIN:return None
                    offset+=n
                    if offset>size:return None
                if offset!=size:return None
            return layouts
        except (ValueError,TypeError,RecursionError,sqlite3.Error):return None
    def older_base_hint(self,authority,target,size,base_pin,version):
        """Advisory only: skip speculative existing-target scan, never final verification."""
        try:
            row=self.db.execute('SELECT version,digest FROM highest WHERE project=?',(authority,)).fetchone()
            if row is None or not row[0]<version or row[1]!=base_pin:return False
            hint=self.db.execute('SELECT size FROM prior_inventory WHERE singleton=1 AND authority=? AND target=?',(authority,str(Path(target).absolute()))).fetchone()
            return hint is not None and hint[0]==size
        except (ValueError,TypeError,sqlite3.Error):return False
    def claim_receipt_challenge(self,challenge,capacity=4096):
        """Consume a preverified challenge locally before network I/O.

        A failed attempt needs a fresh challenge. Trusted state directory
        boundary; copied/deleted state cannot prevent receiver-side replay.
        """
        now=int(time.time())
        if not challenge['issued']<=now<challenge['expires']:raise IntegrityError('receipt challenge expired')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            self.db.execute('CREATE TABLE IF NOT EXISTS receiver_receipt_clock (id INTEGER PRIMARY KEY CHECK(id=1), latest INTEGER NOT NULL)')
            self.db.execute('CREATE TABLE IF NOT EXISTS receiver_receipt_nonces (nonce TEXT PRIMARY KEY, expires INTEGER NOT NULL)')
            row=self.db.execute('SELECT latest FROM receiver_receipt_clock WHERE id=1').fetchone()
            if row and now<row[0]:raise IntegrityError('receiver receipt clock rollback')
            self.db.execute('INSERT INTO receiver_receipt_clock VALUES (1,?) ON CONFLICT(id) DO UPDATE SET latest=excluded.latest',(now,))
            self.db.execute('DELETE FROM receiver_receipt_nonces WHERE expires<=?',(now,))
            if self.db.execute('SELECT 1 FROM receiver_receipt_nonces WHERE nonce=?',(challenge['nonce'],)).fetchone():raise IntegrityError('receiver challenge replay')
            if self.db.execute('SELECT COUNT(*) FROM receiver_receipt_nonces').fetchone()[0]>=capacity:raise IntegrityError('receiver challenge ledger full')
            self.db.execute('INSERT INTO receiver_receipt_nonces VALUES (?,?)',(challenge['nonce'],challenge['expires']))
    def check_release(self,project,version,pin):
        row=self.db.execute('SELECT version,digest FROM highest WHERE project=?',(project,)).fetchone()
        if row and (version<row[0] or (version==row[0] and pin!=row[1])):
            raise IntegrityError('local rollback or conflicting release version')
    def bind_trust_mode(self,project,trust):
        mode=trust.authority if trust is not None else 'legacy'
        self.db.execute('BEGIN IMMEDIATE')
        try:
            row=self.db.execute('SELECT authority FROM trust_mode WHERE project=?',(project,)).fetchone()
            if row and row[0]!=mode:raise IntegrityError('trust mode/root change requires explicit recovery')
            if row is None:
                # Pre-policy state from alpha cannot silently migrate into a
                # different security authority and reset prior version pins.
                old=self.db.execute('SELECT project FROM highest').fetchall()
                if trust is not None and any(len(k)==65+len(project) and k[64:]==':'+project for (k,) in old):
                    raise IntegrityError('legacy state requires explicit migration to root trust')
                self.db.execute('INSERT INTO trust_mode VALUES (?,?)',(project,mode))
            self.db.commit()
        except BaseException:self.db.rollback();raise
    def check_trust(self,trust):
        row=self.db.execute('SELECT generation,digest FROM trust_highest WHERE authority=?',(trust.authority,)).fetchone()
        if row and (trust.generation<row[0] or (trust.generation==row[0] and trust.fingerprint!=row[1])):
            raise IntegrityError('local trust policy rollback or conflict')
    def accept_trust(self,trust):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            self.check_trust(trust)
            self.db.execute('INSERT INTO trust_highest VALUES (?,?,?) ON CONFLICT(authority) DO UPDATE SET generation=excluded.generation,digest=excluded.digest',(trust.authority,trust.generation,trust.fingerprint))
            self.db.commit()
        except BaseException:self.db.rollback();raise
    def accept_release(self,project,version,pin,trust=None):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            if trust is not None:self.check_trust(trust)
            self.check_release(project,version,pin)
            self.db.execute('INSERT INTO highest VALUES (?,?,?) ON CONFLICT(project) DO UPDATE SET version=excluded.version,digest=excluded.digest',(project,version,pin))
            self.db.commit()
        except BaseException:self.db.rollback();raise
