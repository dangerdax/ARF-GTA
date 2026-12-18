"""Research-only explicit calibrated negotiation and independent direct endpoint."""
import hmac
import math
from .direct_source import Denied
from .projected_source import ProjectedSQLSource
STRATEGIES=("reference","retransmit","direct")
WEIGHT_BYTES=65536

def objective(cpu_ns,wire_bytes,weight=WEIGHT_BYTES):
    return cpu_ns/1e6+wire_bytes/weight

def choose(profile,variant,workload,phase,hint_count,*,force_direct=False,breaker_open=False):
    """Pure pre-wave decision using calibration table only. No oracle or holdout.
    An externally asserted breaker-open selects the independent direct route
    for a subsequently admitted request, not a retry after integrity rejection.
    """
    estimates={}
    for strategy in STRATEGIES:
        source_phase="cold" if strategy=="reference" and not hint_count else phase
        try:
            pred=profile[variant][workload][source_phase][strategy]
            if any(not math.isfinite(pred[k]) or pred[k]<0 for k in ("cpu_ns","bytes")):
                raise ValueError("invalid calibrated cost")
            estimates[strategy]=objective(pred["cpu_ns"],pred["bytes"])
        except (KeyError,TypeError,ValueError,OverflowError):
            estimates[strategy]=None
    if force_direct:return "direct",estimates,"force_direct"
    if breaker_open:return "direct",estimates,"breaker_open"
    if any(value is None for value in estimates.values()):
        return "direct",estimates,"invalid_calibration"
    # Deterministic tie prefers retransmission, no dependence on hash ordering.
    winner=min(("retransmit","direct","reference"),key=lambda k:estimates[k])
    return winner,estimates,"minimum_calibrated_cost"

class AuthorizedDirectSource:
    """Independent process, DB, projection/seal and consumer credentials.

    Only the administration token can ingest; query uses a separate
    per-consumer scope credential and never calls an ARF broker or cache.
    """
    def __init__(self,path,token,prefix,consumer_tokens):
        self.source=ProjectedSQLSource(path,token,prefix,path+".projection-key",fused=True)
        self.token=token;self.consumer_tokens=consumer_tokens
    def close(self):self.source.close()
    def process(self,q):
        if type(q) is not dict:raise ValueError("envelope")
        if q.get("op")=="ingest":return self.source.process(q)
        if set(q)!={"version","token","scope","op","mode","ids","force_direct"} or q["op"]!="query" or q["mode"] not in ("auto","direct") or type(q["force_direct"]) is not bool:
            raise ValueError("query contract")
        tok,scope=q["token"],q["scope"]
        if type(tok) is not str or not tok.isascii() or type(scope) is not str or not scope.isascii():
            raise Denied("not authorized")
        allowed=next((v for k,v in self.consumer_tokens.items() if hmac.compare_digest(k,tok)),None)
        if allowed is None or not scope.startswith(allowed):raise Denied("not authorized")
        inner=dict(q);force=inner.pop("force_direct");inner["token"]=self.token
        if force:inner["mode"]="direct"
        return self.source.process(inner)
