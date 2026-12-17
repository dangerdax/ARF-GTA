"""Evaluation-only shared integrity primitives/storage layer for two implementations.

The ARF projection arm and conventional projected SQL comparator use identical
per-row and scope-seal checks, raw hashing and transactional storage rules.
Independent oracle imports none of this. DB-only tampering is detected relative
to intact external key and seal; whole valid-snapshot rollback/key compromise
are outside the authenticated storage boundary. Never deploy as production.
"""
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import stat
import struct

def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True,
                      allow_nan=False).encode("ascii")

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def field(value):
    blob=value.encode("ascii")
    return struct.pack(">I",len(blob))+blob

def row_tag(key,identity,scope,digest,value,size,alert):
    if type(value) is not int or not -1000000<=value<=1000000 or type(size) is not int or size<=0 or type(alert) is not int or alert!=int(value>=900):
        raise ValueError("invalid projection numeric fields")
    if type(digest) is not str or len(digest)!=64:
        raise ValueError("invalid digest")
    return hmac.digest(key,b"projection-row/v1\0"+field(identity)+field(scope)+bytes.fromhex(digest)+
                       struct.pack(">iIB",value,size,alert),"sha256")

def seal_tag(key,scope,count,manifest):
    return hmac.digest(key,b"projection-scope/v1\0"+field(scope)+
                       struct.pack(">I",count)+bytes.fromhex(manifest),"sha256")

def load_key(path,has_existing_data):
    """Separate local key file; refuse missing/replaced-length or overbroad mode."""
    path=Path(path)
    if not path.exists():
        if has_existing_data:
            raise ValueError("projection key missing for an existing store")
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"wb") as f:
            f.write(secrets.token_bytes(32));f.flush();os.fsync(f.fileno())
        parent_fd=os.open(path.parent,os.O_RDONLY)
        try: os.fsync(parent_fd)
        finally: os.close(parent_fd)
    mode=path.lstat().st_mode
    if not stat.S_ISREG(mode) or mode & 0o077:
        raise ValueError("projection key must be a private regular file")
    raw=path.read_bytes()
    if len(raw)!=32:
        raise ValueError("invalid projection key")
    return raw

@dataclass(frozen=True,slots=True)
class Row:
    id: str
    digest: str
    value: int
    size: int
    alert: int

class ProjectionLedger:
    """Raw tables remain owned by the respective evaluation implementation."""
    def __init__(self,db,key_path,table,digest_column):
        if (table,digest_column) not in (("events","hash"),("evidence","digest")):
            raise ValueError("unknown evidence schema")
        self.db,self.table,self.digest_column=db,table,digest_column
        db.execute("PRAGMA foreign_keys=ON")
        if table=="events":
            db.execute("CREATE INDEX IF NOT EXISTS projection_raw_scope ON events(scope,id)")
        # Conventional DirectSource already created evidence_scope(scope,id).
        # Do not give it a redundant second index and excess ingest cost.
        # Same metadata/index/seal schema and identical cryptographic verification
        # for ARF and SQL comparator. No data is automatically backfilled.
        db.executescript(f"""
          CREATE TABLE IF NOT EXISTS projection(
             id TEXT PRIMARY KEY REFERENCES {table}(id), scope TEXT NOT NULL,
             raw_digest TEXT NOT NULL, value INTEGER NOT NULL,
             raw_size INTEGER NOT NULL, alert INTEGER NOT NULL, tag BLOB NOT NULL);
          CREATE INDEX IF NOT EXISTS projection_scope_id ON projection(scope,id);
          CREATE TABLE IF NOT EXISTS projection_seal(
             scope TEXT PRIMARY KEY, count INTEGER NOT NULL,
             manifest TEXT NOT NULL, tag BLOB NOT NULL);
        """)
        existing=any(db.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone() is not None
                     for t in (table,"projection","projection_seal"))
        self.key=load_key(key_path,existing)
        db.commit()

    def manifest(self,rows):
        # Scope rows arrive sorted by raw identity; insertion also sorts before seal.
        return sha(canonical([[r.id,r.digest] for r in rows]))

    def verify_scope(self,scope,allow_empty=False):
        """Caller must hold read/write transaction; verify *every* raw bytes and projection."""
        if not self.db.in_transaction:
            raise ValueError("snapshot transaction required")
        records=[]
        query=f"""SELECT e.id,e.{self.digest_column},e.raw,
             p.scope,p.raw_digest,p.value,p.raw_size,p.alert,p.tag
             FROM {self.table} e LEFT JOIN projection p ON p.id=e.id
             WHERE e.scope=? ORDER BY e.id"""
        for identity,digest,raw,pscope,pdigest,value,size,alert,tag in self.db.execute(query,(scope,)):
            if pscope!=scope or pdigest!=digest or type(raw) is not bytes or len(raw)!=size or sha(raw)!=digest:
                raise ValueError("raw/projection mismatch")
            if type(tag) is not bytes or not hmac.compare_digest(
                    tag,row_tag(self.key,identity,scope,digest,value,size,alert)):
                raise ValueError("projection authentication failure")
            records.append(Row(identity,digest,value,size,alert))
        projected=self.db.execute("SELECT count(*) FROM projection WHERE scope=?",(scope,)).fetchone()[0]
        stored=self.db.execute("SELECT count,manifest,tag FROM projection_seal WHERE scope=?",(scope,)).fetchone()
        if projected!=len(records):
            raise ValueError("missing or orphan projection")
        if not records:
            if stored is not None or not allow_empty:
                raise ValueError("empty/unavailable scope or stale seal")
            return [],None
        manifest=self.manifest(records)
        if stored is None or stored[0]!=len(records) or stored[1]!=manifest or type(stored[2]) is not bytes or not hmac.compare_digest(stored[2],seal_tag(self.key,scope,len(records),manifest)):
            raise ValueError("scope inventory authentication failure")
        return records,manifest

    def _seal(self,scope,rows):
        records=sorted(rows,key=lambda r:r.id)
        manifest=self.manifest(records)
        self.db.execute("""INSERT INTO projection_seal(scope,count,manifest,tag) VALUES(?,?,?,?)
          ON CONFLICT(scope) DO UPDATE SET count=excluded.count,manifest=excluded.manifest,tag=excluded.tag""",
          (scope,len(records),manifest,seal_tag(self.key,scope,len(records),manifest)))

    def write_batch(self,scope,derived):
        """Caller supplies validated canonical bytes and fields, not untrusted metadata.

        Transaction covers raw insert, projection insert, and seal. A collision or
        failure rolls back all three. Existing scope verified before re-sealing.
        """
        self.db.execute("BEGIN IMMEDIATE")
        try:
            prior,_=self.verify_scope(scope,allow_empty=True)
            index={r.id:r for r in prior}
            for identity,raw,value in derived:
                digest=sha(raw)
                size=len(raw);alert=int(value>=900)
                previous=self.db.execute(
                    f"SELECT scope,{self.digest_column},raw FROM {self.table} WHERE id=?",(identity,)).fetchone()
                if previous is not None:
                    # Existing authenticated scope row only; original ID collision rejects.
                    if previous!=(scope,digest,raw) or identity not in index:
                        raise ValueError("identity collision")
                    continue
                self.db.execute(f"INSERT INTO {self.table}(id,scope,{self.digest_column},raw) VALUES(?,?,?,?)",
                                (identity,scope,digest,raw))
                self.db.execute("INSERT INTO projection VALUES(?,?,?,?,?,?,?)",
                                (identity,scope,digest,value,size,alert,row_tag(self.key,identity,scope,digest,value,size,alert)))
                index[identity]=Row(identity,digest,value,size,alert)
                if len(index)>512:
                    raise ValueError("scope capacity")
            if not index:
                raise ValueError("empty ingest")
            self._seal(scope,index.values())
            self.db.commit()
            return len(index)
        except BaseException:
            self.db.rollback()
            raise

    def retrieve(self,scope,ids):
        if not self.db.in_transaction:
            raise ValueError("snapshot transaction required")
        if not ids:
            return []
        placeholders=",".join("?" for _ in ids)
        rows=self.db.execute(f"SELECT raw FROM {self.table} WHERE scope=? AND id IN ({placeholders}) ORDER BY id",(scope,*ids)).fetchall()
        if len(rows)!=len(ids):
            raise ValueError("required evidence missing")
        return [json.loads(r[0]) for r in rows]
