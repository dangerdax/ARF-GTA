"""Offline, no-overwrite recovery of independently witnessed security state.

Copies only the verified logical state into a fresh, known schema. It does
not copy arbitrary SQLite pages, approve an ACL, sign an anchor, promote a
candidate into service, or replace/remove the original state. The caller
must stop the service and other writers, use private operator-owned
directories, and supply the newest independently retained approval.
"""
import hashlib
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
import time

from .metadata import canonical
from .security_state import (CHECKPOINT_TABLE_SQL, EVENT_TABLE_SQL, MAX_STATE_ROW_BYTES,
                             _export, _verify_schema, _verify_witnessed_db)
from .witness import check_lineage, open_witness, policy_file

MAX_RECOVERY_BYTES=128*1024*1024
READ_SECONDS=30
SIDECARS=('-wal','-shm','-journal')


def _private_path(value):
    path=Path(value)
    parent=path.parent.resolve(strict=True)
    st=parent.stat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.geteuid() or st.st_mode&0o077:
        raise ValueError('recovery directory must be operator-owned and owner-only')
    if path.name in ('','.','..') or path.name.endswith(SIDECARS):
        raise ValueError('invalid recovery database name')
    return parent/path.name


def _check_file(path):
    st=path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid() or st.st_nlink!=1 or st.st_mode&0o077:
        raise ValueError('recovery input must be private, owner-only regular file')
    if not 0<=st.st_size<=MAX_RECOVERY_BYTES:raise ValueError('recovery input exceeds size bound')


def _check_sidecars(path,*,allow):
    for suffix in SIDECARS:
        sidecar=Path(str(path)+suffix)
        if os.path.lexists(sidecar):
            if not allow:raise ValueError('recovery candidate has SQLite sidecar')
            _check_file(sidecar)


def _vacant(path):
    if os.path.lexists(path):raise FileExistsError('refuse to overwrite recovery output')
    _check_sidecars(path,allow=False)


def _read_verified(path,body,expected_policy,*,allow_sidecars):
    _check_file(path);_check_sidecars(path,allow=allow_sidecars)
    end=time.monotonic()+READ_SECONDS
    db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=1)
    try:
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA query_only=ON')
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,MAX_STATE_ROW_BYTES)
        db.set_progress_handler(lambda: int(time.monotonic()>end),1000)
        db.execute('BEGIN')
        if db.execute('PRAGMA page_count').fetchone()[0]*db.execute('PRAGMA page_size').fetchone()[0]>MAX_RECOVERY_BYTES:
            raise ValueError('recovery SQLite page budget exceeded')
        _verify_schema(db)
        if db.execute('PRAGMA integrity_check(1)').fetchall()!=[('ok',)]:
            raise ValueError('recovery SQLite integrity check failed')
        export=_export(db,body['checkpoint']['capacity'])
        budget=check_lineage(export,body)
        if export['policy']!=expected_policy:
            raise ValueError('recovery requires the exact approved policy already installed')
        if time.monotonic()>end:raise ValueError('recovery verification deadline exceeded')
        return export,budget
    finally:db.close()


def _write_fresh(path,export,body):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
    db=sqlite3.connect(path,timeout=1)
    try:
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA journal_mode=DELETE')
        db.execute('PRAGMA synchronous=FULL')
        db.execute('BEGIN IMMEDIATE')
        db.execute(CHECKPOINT_TABLE_SQL);db.execute(EVENT_TABLE_SQL)
        p=export['policy'];s=export['journal'];h=s['head']
        db.execute('INSERT INTO security_checkpoint VALUES (1,?,?,?,?,?,?)',
                   (s['mode'],p['generation'],p['fingerprint'],s['capacity'],h['sequence'],h['digest']))
        db.executemany('INSERT INTO security_events VALUES (?,?,?)',
                       ((r['event']['sequence'],canonical(r['event']),r['digest']) for r in s['events']))
        _verify_witnessed_db(db,s['capacity'],body)
        db.commit()
    finally:db.close()
    _check_file(path);_check_sidecars(path,allow=False)


def _publish(stage,output):
    # A same-directory hardlink is an atomic no-clobber publication.
    # If a crash leaves both links, normal state-opening rejects nlink>1.
    # The old source is untouched; inspect the private staging directory.
    _vacant(output)
    with stage.open('rb') as f:
        os.fsync(f.fileno())
        sha=hashlib.file_digest(f,'sha256').hexdigest()
    size=stage.stat().st_size
    os.link(stage,output,follow_symlinks=False)
    stage.unlink()
    fd=os.open(output.parent,os.O_RDONLY|getattr(os,'O_DIRECTORY',0))
    try:os.fsync(fd)
    finally:os.close(fd)
    return sha,size


def verified_state_copy(source,output,acl,approval,witness_public_key,origin_id,*,restore=False,offline=False):
    """Create a verified, compact candidate; no automatic service promotion."""
    if offline is not True:raise ValueError('operator must confirm offline service and writers')
    source=_private_path(source);output=_private_path(output)
    _vacant(output)
    body=open_witness(approval,witness_public_key,origin_id)
    expected=policy_file(acl)
    if expected!=body['approved_policy']:raise ValueError('recovery ACL not approved by witness')
    original,budget=_read_verified(source,body,expected,allow_sidecars=not restore)
    # A separately verified candidate is compared against the original
    # transaction's exact logical export before any publication.
    with tempfile.TemporaryDirectory(dir=output.parent,prefix='.arf-recovery-') as directory:
        stage=Path(directory)/'candidate.sqlite'
        _write_fresh(stage,original,body)
        copied,copy_budget=_read_verified(stage,body,expected,allow_sidecars=False)
        if copied!=original or copy_budget!=budget:raise ValueError('recovery candidate differs from verified source')
        sha,size=_publish(stage,output)
    return dict(schema='arf-security-recovery/1',operation='restore' if restore else 'backup',
                policy_generation=expected['generation'],journal_head=original['journal']['head'],
                retained_events=len(original['journal']['events']),remaining_witness_budget=budget,
                file_sha256=sha,file_bytes=size,promoted=False)
