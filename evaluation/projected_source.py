"""Strong conventional SQL comparator with equivalent authenticated projection.

Independent source ingest validation and SQL aggregate/selection. Shared generic
projection ledger deliberately gives identical integrity checks/precomputation,
key separation, indexes and transactional durability; does not import ARF/oracle.
"""
import hmac
from .direct_source import DirectSource, Denied, validated_event
from .wire import encode
from .projection_ledger import ProjectionLedger

class ProjectedSQLSource(DirectSource):
    def __init__(self,path,token,prefix,key_path,*,fused=False,ledger_cls=ProjectionLedger):
        self.fused=fused
        super().__init__(path,token,prefix)
        try:
            self.ledger=ledger_cls(self.db,key_path,"evidence","digest")
        except BaseException:
            self.close()
            raise
    def process(self,q):
        if type(q) is not dict or q.get("version")!="arf/1":
            raise ValueError("protocol")
        token,scope=q.get("token"),q.get("scope")
        if type(token) is not str or not token.isascii() or not hmac.compare_digest(token,self.token) or type(scope) is not str or not scope.isascii() or not scope.isprintable() or len(scope)>128 or not scope.startswith(self.prefix):
            raise Denied("not authorized")
        common={"version","token","scope","op"}
        if q.get("op")=="ingest":
            rows=q.get("events")
            if set(q)!=common|{"events"} or type(rows) is not list or not 0<len(rows)<=512:
                raise ValueError("ingest")
            def derived():
                for e in rows:
                    validated_event(e,scope)
                    yield e["id"],encode(e),e["value"]
            n=self.ledger.write_batch(scope,derived())
            return dict(ok=True,version="arf/1",committed_count=n,schema="observation.v1")
        if q.get("op")!="query" or set(q)!=common|{"mode","ids"}:
            raise ValueError("query")
        ids=q["ids"]
        if q["mode"] not in ("auto","direct") or type(ids) is not list or len(ids)>512 or any(type(i) is not str for i in ids) or len(ids)!=len(set(ids)):
            raise ValueError("invalid query")
        self.db.execute("BEGIN")
        try:
            rows,manifest=self.ledger.verify_scope(scope)
            if not set(ids).issubset({r.id for r in rows}):
                raise ValueError("unavailable evidence")
            if self.fused:
                # Stronger anti-overclaim comparator: conventional direct path
                # reuses the already verified values instead of scanning SQL again.
                count=len(rows)
                total=sum(r.value for r in rows)
                minimum=min(r.value for r in rows); maximum=max(r.value for r in rows)
                alerts=sum(r.alert for r in rows)
            else:
                # SQL projection aggregates in the same verified transaction.
                count,total,minimum,maximum,alerts=self.db.execute(
                    "SELECT count(*),sum(value),min(value),max(value),sum(alert) FROM projection WHERE scope=?",(scope,)).fetchone()
            if count!=len(rows) or abs(total)>2**53-1:
                raise ValueError("invalid aggregate")
            full=q["mode"]=="direct" or len(ids)==count
            if full:
                chosen=[r.id for r in rows]
            elif self.fused:
                wanted=set(ids)
                chosen=[r.id for r in rows if r.alert or r.id in wanted]
            else:
                predicate="alert=1"
                if ids: predicate+=" OR id IN ("+",".join("?" for _ in ids)+")"
                chosen=[r[0] for r in self.db.execute("SELECT id FROM projection WHERE scope=? AND ("+predicate+") ORDER BY id",(scope,*ids))]
            records=self.ledger.retrieve(scope,chosen)
            summary=dict(type="summary.v1",schema="summary.v1",scope=scope,count=count,sum=total,min=minimum,max=maximum,
                         alerts=alerts,threshold=900,manifest_sha256=manifest)
            return dict(ok=True,version="arf/1",schema="summary.v1",summary=summary,
                        route="direct" if full else "relay",records=records)
        finally: self.db.rollback()
