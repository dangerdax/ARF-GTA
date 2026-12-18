"""ARF a13 candidate: partial-feedback physical-component residual learning.

Research only, shadow recommendations never authorize a transport. A fitted
coefficient is an empirical correction, not identifiable physical throughput
or a probability bound. State is local, bounded and single-threaded.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
from math import exp, isfinite, log, sqrt
from .policy import cost_at, validate_hints
from .recovery_intelligence import Decision

def components(c,size,params):
    """Exact decomposition of existing nominal cost model."""
    link,rtt,rebuild,decode=params
    delta=not c.name.startswith('whole')
    return (c.wire/(link*1e6/8),c.requests*(rtt/1000+(.001 if delta else 0)),
            (size/rebuild if delta else 0)+c.compressed/decode+c.base_scan/rebuild)

def solve(a,b):
    """Small positive-ridge linear system; Gaussian elimination with pivoting."""
    m=[list(row)+[value] for row,value in zip(a,b)]
    n=len(b)
    for i in range(n):
        p=max(range(i,n),key=lambda j:abs(m[j][i]))
        if abs(m[p][i])<1e-10:raise ValueError('ill-conditioned model')
        m[i],m[p]=m[p],m[i]
        z=m[i][i]
        m[i]=[v/z for v in m[i]]
        for j in range(n):
            if j!=i:
                f=m[j][i]
                m[j]=[v-f*w for v,w in zip(m[j],m[i])]
    return [r[-1] for r in m]

@dataclass
class ComponentModel:
    count:int=0
    last:int=0
    gram:list=field(default_factory=lambda:[[0.0]*3 for _ in range(3)])
    rhs:list=field(default_factory=lambda:[0.0]*3)
    scalar:float=0.
    error:float=.08
    change:float=0.
    changes:int=0
    coefficients:tuple=(1.,1.,1.)

    def predict(self,weights,scalar_only=False):
        if scalar_only:return exp(self.scalar)
        return sum(w*c for w,c in zip(weights,self.coefficients))

    def update(self,x,ratio,tick,scalar_only=False):
        # Bound single-point influence: grossly unexpected timing is a separate
        # diagnostics problem. Never accept invalid/nonverified telemetry.
        y=max(.05,min(20.,ratio))
        res=log(y)-log(max(.05,self.predict(x,scalar_only)))
        self.change=max(-2.,min(2.,.7*self.change+res))
        shift=abs(self.change)>.55
        decay=.35 if shift else .94
        alpha=.65 if shift else .14
        self.scalar=(1-alpha)*self.scalar+alpha*log(y)
        self.error=(1-alpha)*self.error+alpha*abs(res)
        if shift:self.change=0.;self.changes+=1
        for i in range(3):
            self.rhs[i]=decay*self.rhs[i]+x[i]*y
            for j in range(3):
                self.gram[i][j]=decay*self.gram[i][j]+x[i]*x[j]
        # Shrink ambiguous coefficients toward the scalar residual estimate.
        # Regularizer keeps poorly excited feature directions bounded.
        ridge=.15
        prior=exp(self.scalar)
        a=[[self.gram[i][j]+(ridge if i==j else 0.) for j in range(3)] for i in range(3)]
        b=[self.rhs[i]+ridge*prior for i in range(3)]
        self.coefficients=tuple(max(.05,min(20.,v)) for v in solve(a,b))
        self.count+=1;self.last=tick
        return shift

class ComponentRecoverySelector:
    def __init__(self,extra_fraction=.35,route_limit=32,probe_every=24,scalar_only=False,risk_slack=None):
        if not (isfinite(extra_fraction) and 0<=extra_fraction<=1 and
                type(route_limit) is int and 1<=route_limit<=64 and
                type(probe_every) is int and 8<=probe_every<=256 and type(scalar_only) is bool and
                (risk_slack is None or (isfinite(risk_slack) and 0<=risk_slack<=.10))):
            raise ValueError('invalid recovery settings')
        self.extra_fraction=extra_fraction;self.route_limit=route_limit
        self.probe_every=probe_every;self.scalar_only=scalar_only;self.risk_slack=risk_slack
        self.models=OrderedDict();self.tick=self.raw_bytes=self.extra_bytes=self.probes=self.changes=0
        self.pending=None;self._weights={}

    def plan(self,options,baseline,size,params,context):
        if self.pending is not None:raise RuntimeError('close pending observation first')
        if not isinstance(context,str) or not 0<len(context)<=128:raise ValueError('invalid context')
        if type(size) is not int or size<=0:raise ValueError('invalid size')
        if len(params)!=4:raise ValueError('invalid params')
        validate_hints(*params[:2])
        if not all(isfinite(x) and x>0 for x in params[2:]):raise ValueError('invalid service rates')
        options=list(options)
        if not 1<=len(options)<=32 or len({c.name for c in options})!=len(options):raise ValueError('invalid candidate set')
        by_name={c.name:c for c in options}
        if baseline.name not in by_name or by_name[baseline.name]!=baseline:raise ValueError('baseline not in candidate set')
        if any(not isinstance(c.name,str) or not 0<len(c.name)<=64 or
               any(type(v) is not int or v<0 for v in (c.wire,c.requests,c.compressed,c.base_scan)) for c in options):
            raise ValueError('invalid candidate')
        pred={c.name:cost_at(c,size,params) for c in options}
        if not all(isfinite(v) and v>0 for v in pred.values()):raise ValueError('invalid nominal cost')
        features={c.name:tuple(v/pred[c.name] for v in components(c,size,params)) for c in options}
        self.tick+=1;self.raw_bytes+=size
        budget=int(self.extra_fraction*self.raw_bytes)-self.extra_bytes
        eligible=[c for c in options if c.wire<=max(size,baseline.wire) and max(0,c.wire-baseline.wire)<=budget]
        scores={}
        for c in eligible:
            m=self.models.get(c.name)
            if m:
                center=pred[c.name]*m.predict(features[c.name],self.scalar_only)
                width=min(.35,.025+m.error/sqrt(min(m.count,16))+(self.tick-m.last)/800)
            else:center=pred[c.name];width=.20
            scores[c.name]=(center,center*exp(width))
        best=min(eligible,key=lambda c:(scores[c.name][1],c.wire,c.name))
        chosen=baseline;reason='baseline'
        # A conservative advantage test; no estimate constitutes a guarantee.
        if best.name!=baseline.name and scores[best.name][1]<.98*scores[baseline.name][0]:
            chosen=best;reason='component-recovery'
        if self.risk_slack is not None:
            # Satisficing frontier: among routes close to the best conservative
            # estimate, minimize incremental bytes rather than chasing latency.
            cap=scores[best.name][1]*(1+self.risk_slack)
            near=[c for c in eligible if scores[c.name][1]<=cap]
            lower_wire=min(near,key=lambda c:(max(0,c.wire-baseline.wire),scores[c.name][1],c.wire,c.name))
            if baseline in near:
                chosen,reason=baseline,'baseline'
            elif scores[lower_wire.name][1]<scores[baseline.name][0]:
                chosen,reason=lower_wire,'component-recovery'
        # Only probe stale candidates that would be competitive under nominal
        # conditions. Bound cumulative probe count and wire reservations.
        candidates=[c for c in eligible if c.name!=chosen.name and
                    (c.name not in self.models or self.tick-self.models[c.name].last>=self.probe_every*2) and
                    pred[c.name]<=1.10*pred[chosen.name] and
                    scores[c.name][0]<=2*scores[chosen.name][0] and
                    (self.risk_slack is None or scores[c.name][1]<=1.10*scores[chosen.name][1])]
        if candidates and self.probes<self.tick//self.probe_every:
            chosen=min(candidates,key=lambda c:(pred[c.name],c.name));reason='stale-probe';self.probes+=1
        extra=max(0,chosen.wire-baseline.wire);self.extra_bytes+=extra
        self.pending=Decision(self.tick,context,baseline.name,chosen.name,reason,tuple(sorted(pred.items())),extra)
        self._weights=features
        return self.pending

    def observe(self,decision,route,seconds,verified):
        if decision is None or decision is not self.pending:raise ValueError('stale or foreign decision')
        if route not in (decision.authorized,decision.recommended):raise ValueError('unobserved route')
        if verified is not True:self.pending=None;self._weights={};return False
        if not isfinite(seconds) or seconds<=0:raise ValueError('invalid duration')
        ratio=seconds/dict(decision.costs)[route]
        if not isfinite(ratio) or ratio<=0:raise ValueError('invalid residual')
        if route not in self.models:
            if len(self.models)>=self.route_limit:self.models.popitem(last=False)
            self.models[route]=ComponentModel()
        self.models.move_to_end(route)
        shift=self.models[route].update(self._weights[route],ratio,self.tick,self.scalar_only)
        self.changes+=int(shift);self.pending=None;self._weights={}
        return shift
