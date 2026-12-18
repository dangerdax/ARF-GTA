"""Experimental ARF canonical projection; original DataPlane untouched."""
import hmac
import time
from relayfabric.core import encode,validate
from relayfabric.service import DataPlane,MAX_RECORDS,VERSION,compressed
from relayfabric.metrics import default_metrics as metrics
from .lean_candidate import SELECTED_RAW_FRACTION, MIN_RAW_BYTES_AVOIDED
from .projection_ledger import ProjectionLedger

class ProjectedDataPlane(DataPlane):
    def __init__(self,store,token,scope_prefix,key_path,*,ledger_cls=ProjectionLedger):
        super().__init__(store,token,scope_prefix)
        self.ledger=ledger_cls(store.db,key_path,"events","hash")

    def process(self,request):
        if not isinstance(request,dict) or request.get("op") not in ("ingest","query"):
            return super().process(request)
        t0=time.perf_counter()
        metrics.inc("requests_total")
        try:
            if request.get("version")!=VERSION: raise ValueError("invalid protocol")
            token,scope=request.get("token"),request.get("scope")
            if not isinstance(token,str) or not token.isascii() or not hmac.compare_digest(token,self.token) or not isinstance(scope,str) or not scope.isascii() or not scope.isprintable() or len(scope)>128 or not scope.startswith(self.scope_prefix):
                metrics.inc("auth_failures")
                raise PermissionError("not authorized")
            common={"version","token","scope","op"}
            if request["op"]=="ingest":
                data=request.get("events")
                if set(request)!=common|{"events"} or not isinstance(data,list) or not 0<len(data)<=MAX_RECORDS:
                    raise ValueError("invalid ingest contract")
                # Single validation and canonical encoding per input. Digest is
                # computed once by the transaction-owning ledger.
                def derived():
                    for event in data:
                        validate(event)
                        if event["scope"]!=scope: raise PermissionError("not authorized")
                        yield event["id"],encode(event),event["value"]
                count=self.ledger.write_batch(scope,derived())
                metrics.inc("ingest_events",len(data))
                metrics.observe("ingest_batch_size",len(data))
                out=compressed(dict(ok=True,version=VERSION,committed_count=count,schema="observation.v1"))
            else:
                if set(request) not in (common|{"mode","ids"},common|{"mode","ids","force_direct"}):
                    raise ValueError("query contract")
                ids,mode=request["ids"],request["mode"]
                if mode not in ("auto","direct","relay") or not isinstance(ids,list) or len(ids)>MAX_RECORDS or any(not isinstance(i,str) for i in ids) or len(ids)!=len(set(ids)):
                    raise ValueError("invalid query")
                requested=set(ids)
                db=self.store.db
                db.execute("BEGIN")
                try:
                    rows,manifest=self.ledger.verify_scope(scope)
                    if not requested.issubset({r.id for r in rows}): raise ValueError("unavailable evidence")
                    values=[r.value for r in rows]
                    total=sum(values)
                    if abs(total)>2**53-1: raise ValueError("unsafe sum")
                    summary=dict(type="summary.v1",schema="summary.v1",scope=scope,
                                 count=len(rows),sum=total,min=min(values),max=max(values),
                                 alerts=sum(r.alert for r in rows),threshold=900,manifest_sha256=manifest)
                    selected=[r for r in rows if r.id in requested or r.alert]
                    all_size=sum(r.size for r in rows);selected_size=sum(r.size for r in selected)
                    if bool(request.get("force_direct",False)) or mode=="direct" or len(ids)==len(rows):
                        route="direct"
                    elif mode=="relay": route="relay"
                    else:
                        route="relay" if len(selected)<len(rows) and selected_size<=SELECTED_RAW_FRACTION*all_size and all_size-selected_size>=MIN_RAW_BYTES_AVOIDED else "direct"
                    chosen=rows if route=="direct" else selected
                    records=self.ledger.retrieve(scope,[r.id for r in chosen])
                    out=compressed(dict(ok=True,version=VERSION,summary=summary,schema="summary.v1",
                                        route=route,records=records))
                finally:
                    db.rollback()
                metrics.inc("route_"+route)
            metrics.observe("request_latency_ms",(time.perf_counter()-t0)*1000)
            return out
        except Exception:
            metrics.inc("errors")
            raise
