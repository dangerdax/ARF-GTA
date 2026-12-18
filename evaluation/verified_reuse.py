"""Research-only exact reuse of authenticated projection computations.

All raw bytes are hashed on every read and the scope seal is reauthenticated.
Only exact previously authenticated row metadata and manifest may be reused.
The cache is an optimization, not an authority; whole valid snapshot rollback,
process/key compromise and external freshness remain outside this boundary.
"""
from collections import OrderedDict
import hmac
import json
from .projection_ledger import ProjectionLedger, Row, sha, row_tag, seal_tag

class ReuseLedger(ProjectionLedger):
    def __init__(self, *args, max_scopes=64):
        super().__init__(*args)
        if max_scopes < 1:
            raise ValueError("cache bound")
        self.max_scopes = max_scopes
        self._cache = OrderedDict()
        self._snapshot = None

    def verify_scope(self, scope, allow_empty=False):
        if not self.db.in_transaction:
            raise ValueError("snapshot transaction required")
        self._snapshot = None
        previous, old_ids, old_manifest = self._cache.get(scope, ({}, (), None))
        records, index, raw_records = [], {}, {}
        sql = f"""SELECT e.id,e.{self.digest_column},e.raw,
            p.scope,p.raw_digest,p.value,p.raw_size,p.alert,p.tag
            FROM {self.table} e LEFT JOIN projection p ON p.id=e.id
            WHERE e.scope=? ORDER BY e.id"""
        for identity,digest,raw,pscope,pdigest,value,size,alert,tag in self.db.execute(sql,(scope,)):
            if (pscope != scope or pdigest != digest or type(raw) is not bytes
                    or type(identity) is not str or type(digest) is not str
                    or type(value) is not int or type(size) is not int or type(alert) is not int
                    or type(tag) is not bytes or len(raw) != size or sha(raw) != digest):
                raise ValueError("raw/projection mismatch")
            fields = (digest, value, size, alert, tag)
            cached = previous.get(identity)
            if cached is not None and cached[0] == fields:
                row = cached[1]
            else:
                if not hmac.compare_digest(tag,row_tag(self.key,identity,scope,digest,value,size,alert)):
                    raise ValueError("projection authentication failure")
                row = Row(identity,digest,value,size,alert)
            records.append(row)
            index[identity] = (fields,row)
            raw_records[identity] = raw

        projected = self.db.execute("SELECT count(*) FROM projection WHERE scope=?",(scope,)).fetchone()[0]
        seal = self.db.execute("SELECT count,manifest,tag FROM projection_seal WHERE scope=?",(scope,)).fetchone()
        if projected != len(records):
            raise ValueError("missing or orphan projection")
        if not records:
            if seal is not None or not allow_empty:
                raise ValueError("empty/unavailable scope or stale seal")
            self._cache.pop(scope,None)
            return [],None
        ids = tuple((r.id,r.digest) for r in records)
        manifest = old_manifest if ids == old_ids else self.manifest(records)
        if (seal is None or seal[0] != len(records) or seal[1] != manifest
                or type(seal[2]) is not bytes or not hmac.compare_digest(
                    seal[2],seal_tag(self.key,scope,len(records),manifest))):
            raise ValueError("scope inventory authentication failure")
        self._cache[scope] = (index,ids,manifest)
        self._cache.move_to_end(scope)
        if len(self._cache)>self.max_scopes:
            self._cache.popitem(last=False)
        self._snapshot = (scope,raw_records)
        return records,manifest

    def retrieve(self, scope, ids):
        # Reuse bytes from the immediately verified transaction, not cached
        # decoded dicts. The caller still owns the read transaction.
        if not self.db.in_transaction or self._snapshot is None or self._snapshot[0]!=scope:
            raise ValueError("verified snapshot required")
        try:
            return [json.loads(self._snapshot[1][i]) for i in sorted(ids)]
        except KeyError as exc:
            raise ValueError("required evidence missing") from exc

    def clear_snapshot(self):
        self._snapshot = None
