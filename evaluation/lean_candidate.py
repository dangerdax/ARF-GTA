"""Research-only lean v0.3 query candidate. NOT the product service.

Retains validation, raw digest verification, canonical summary manifest,
exact record selection and pinned SQLite snapshot. Uses a new conservative
one-compression routing heuristic, not v0.3's measured-gzip 5% rule.
No product version, schema or observation/summary contract change.
"""
import hmac
import json
import time
from relayfabric.core import digest, encode, validate
from relayfabric.service import DataPlane, MAX_RECORDS, VERSION, compressed
from relayfabric.metrics import default_metrics as metrics

# Predeclared hypothesis, not tuned on benchmark results. Raw byte ratio is not
# a guarantee of compressed byte savings. Full fidelity/forced paths win.
SELECTED_RAW_FRACTION = 0.50
MIN_RAW_BYTES_AVOIDED = 128

class LeanDataPlane(DataPlane):
    def __init__(self, store, token, scope_prefix):
        super().__init__(store, token, scope_prefix)
        # Test database only. Improve scope lookup without changing observations.
        store.db.execute("CREATE INDEX IF NOT EXISTS lean_events_scope_id ON events(scope,id)")
        store.db.commit()

    def process(self, request):
        if not isinstance(request,dict) or request.get("op")!="query":
            return super().process(request)
        t0=time.perf_counter()
        metrics.inc("requests_total")
        try:
            if request.get("version")!=VERSION:
                raise ValueError("invalid protocol")
            token=request.get("token")
            if not isinstance(token,str) or not token.isascii() or not hmac.compare_digest(token,self.token):
                metrics.inc("auth_failures")
                raise PermissionError("not authorized")
            scope=request.get("scope")
            if (not isinstance(scope,str) or not scope.isascii() or not scope.isprintable()
                    or len(scope)>128 or not scope.startswith(self.scope_prefix)):
                metrics.inc("auth_failures")
                raise PermissionError("not authorized")
            common={"version","token","scope","op"}
            if set(request) not in (common|{"ids","mode"},common|{"ids","mode","force_direct"}):
                raise ValueError("invalid query contract")
            ids,mode=request["ids"],request["mode"]
            # Preserve the current protocol's force-direct truthiness semantics.
            force_direct=bool(request.get("force_direct",False))
            if mode not in ("auto","direct","relay") or not isinstance(ids,list) or len(ids)>MAX_RECORDS or any(not isinstance(i,str) for i in ids):
                raise ValueError("invalid query")
            if len(set(ids))!=len(ids):
                raise ValueError("duplicate or unavailable record")
            required=set(ids)
            must_full=force_direct or mode=="direct"
            db=self.store.db
            db.execute("BEGIN")
            try:
                count=total=alerts=raw_total=raw_selected=0
                low,high=1000001,-1000001
                leaves=[]; seen=set(); chosen_records=[]
                # Verify and validate every raw observation, in a stable snapshot.
                # Unselected dicts are transient; only required records are retained.
                for row_id,stored,raw in db.execute(
                    "SELECT id,hash,raw FROM events WHERE scope=? ORDER BY id",(scope,)
                ):
                    if digest(raw)!=stored: raise ValueError("evidence integrity failure")
                    event=json.loads(raw)
                    validate(event)
                    if event["scope"]!=scope or event["id"]!=row_id or row_id in seen:
                        raise ValueError("mixed scope or identity mismatch")
                    seen.add(row_id)
                    v=event["value"]
                    count+=1; total+=v; low=min(low,v); high=max(high,v)
                    is_alert=v>=900; alerts+=int(is_alert)
                    # Preserve canonical manifest even if stored raw is noncanonical.
                    # Reuse the already verified hash only when bytes are identical.
                    canonical=encode(event)
                    leaves.append([row_id,stored if canonical==raw else digest(canonical)])
                    raw_total+=len(raw)
                    if must_full or row_id in required or is_alert:
                        chosen_records.append(event);raw_selected+=len(raw)
                if not count or not required.issubset(seen) or abs(total)>2**53-1:
                    raise ValueError("no observations or unavailable evidence")
                summary={"type":"summary.v1","schema":"summary.v1","scope":scope,
                         "count":count,"sum":total,"min":low,"max":high,"alerts":alerts,
                         "threshold":900,"manifest_sha256":digest(encode(sorted(leaves)))}
                # The route rule changes in the research candidate, not the result
                # fidelity. Explicit relay and force/full retrieval retain original behavior.
                if must_full or len(ids)==count:
                    route="direct"
                elif mode=="relay":
                    route="relay"
                else:
                    route="relay" if (len(chosen_records)<count and raw_selected <= SELECTED_RAW_FRACTION*raw_total
                                     and raw_total-raw_selected>=MIN_RAW_BYTES_AVOIDED) else "direct"
                if route=="direct" and len(chosen_records)!=count:
                    # Re-read the same pinned snapshot only when a full response
                    # is chosen. Integrity was verified for every row above.
                    chosen_records=[json.loads(raw) for (raw,) in db.execute(
                        "SELECT raw FROM events WHERE scope=? ORDER BY id",(scope,))]
                # Construct and compress one response, never the losing path.
                result=compressed(dict(ok=True,version=VERSION,summary=summary,
                                       schema="summary.v1",route=route,records=chosen_records))
            finally:
                db.rollback()
            metrics.inc("route_"+route)
            metrics.observe("request_latency_ms",(time.perf_counter()-t0)*1000)
            return result
        except Exception:
            metrics.inc("errors")
            raise
