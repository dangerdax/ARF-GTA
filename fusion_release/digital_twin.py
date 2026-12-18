"""Bounded recursive stage-cost twin. Shadow only; cannot execute a route.

Recursion is a filter update across completed transfers, not a recursive
network operation. Estimates are local empirical envelopes, NOT guarantees.
"""
from collections import OrderedDict
from dataclasses import dataclass
from math import exp, isfinite, log
from .policy import STRATEGIES, cost_at, validate_hints

STAGES=('init_manifest','planning','execution','verification','installation','advisory')
MAX_NS=24*3600*10**9

@dataclass
class _Filter:
    count:int=0
    center:float=0.
    deviation:float=.15
    last:int=0
    shifts:int=0

    def update(self,value,tick):
        # A regime break invalidates previous confidence instead of letting
        # a large accumulated sample count mask the newest evidence.
        if not self.count or abs(value-self.center)>log(2):
            self.shifts+=int(self.count>0)
            self.center=value;self.deviation=.35;self.count=1
        else:
            error=value-self.center
            self.center+=.25*error
            self.deviation=.75*self.deviation+.25*abs(error)
            self.count=min(256,self.count+1)
        self.last=tick

    def bounds(self,nominal,tick):
        age=tick-self.last
        if self.count<3 or age>256:return None
        center=nominal*exp(self.center)
        width=min(2.,.12+2*self.deviation+age/512)
        return center*exp(-width),center,center*exp(width)

@dataclass(frozen=True)
class TwinDecision:
    sequence:int
    authorized:str
    recommended:str
    reason:str
    # Sorted immutable route estimates, seconds: lower, center, upper.
    forecasts:tuple

class DigitalTwin:
    """One pending decision; only the actually authorized route can teach.

    The caller must isolate trust domains/tenants and supply a stable context.
    No persisted global state, probes, autonomous I/O or policy authority.
    """
    def __init__(self,max_entries=128):
        if type(max_entries) is not int or not 2<=max_entries<=512:
            raise ValueError('invalid twin capacity')
        self.max_entries=max_entries;self._models=OrderedDict()
        self.tick=self.shifts=0;self.pending=None;self._snapshot=None

    def _learn(self,key,value):
        if key not in self._models:
            if len(self._models)>=self.max_entries:self._models.popitem(last=False)
            self._models[key]=_Filter()
        f=self._models[key];before=f.shifts
        f.update(max(-20.,min(20.,value)),self.tick)
        self.shifts+=f.shifts-before
        self._models.move_to_end(key)
        return f.shifts!=before

    def _bounds(self,key,nominal):
        f=self._models.get(key)
        return f.bounds(nominal,self.tick) if f else None

    def plan(self,options,baseline,size,params,context):
        if self.pending is not None:raise RuntimeError('close pending observation first')
        if not isinstance(context,str) or not 0<len(context)<=128:raise ValueError('invalid context')
        if type(size) is not int or not 0<size<=2**50:raise ValueError('invalid size')
        if len(params)!=4:raise ValueError('invalid parameters')
        validate_hints(*params[:2])
        if any(not isinstance(v,(int,float)) or not isfinite(v) or not 1<=v<=1e15 for v in params[2:]):
            raise ValueError('invalid service rate')
        options=list(options)
        if not 1<=len(options)<=32 or len({c.name for c in options})!=len(options):raise ValueError('invalid options')
        if baseline not in options:raise ValueError('baseline not available')
        if any(c.name not in STRATEGIES or c.name=='auto' or any(type(v) is not int or not 0<=v<=2**50
                for v in (c.wire,c.requests,c.raw_network,c.compressed,c.base_scan)) for c in options):
            raise ValueError('invalid candidate')
        # Adjacent powers of two share estimates; distant sizes abstain.
        scope=(context,(size.bit_length()-1)//2)
        nominal={c.name:max(1e-6,cost_at(c,size,params)-c.base_scan/params[2]) for c in options}
        self.tick+=1
        overhead=self._bounds((scope,'overhead'),1.)
        estimates={}
        if overhead:
            for c in options:
                execution=self._bounds((scope,c.name),nominal[c.name])
                if execution:estimates[c.name]=tuple(a+b for a,b in zip(overhead,execution))
        selected=baseline.name;reason='insufficient-fresh-evidence'
        if baseline.name in estimates:
            reason='no-safe-advantage'
            safe=[c for c in options if c.name!=baseline.name and c.wire<=baseline.wire and c.name in estimates
                  and estimates[c.name][2]<.95*estimates[baseline.name][0]]
            if safe:
                selected=min(safe,key=lambda c:(estimates[c.name][2],c.wire,c.name)).name
                reason='bounded-twin-advantage'
        self.pending=TwinDecision(self.tick,baseline.name,selected,reason,tuple(sorted(estimates.items())))
        self._snapshot=(scope,nominal[baseline.name])
        return self.pending

    def observe(self,decision,route,timing,*,verified,auto_plan):
        if decision is None or decision is not self.pending:raise ValueError('stale or foreign decision')
        if route!=decision.authorized:raise ValueError('cannot learn unexecuted recommendation')
        if type(auto_plan) is not bool:raise ValueError('invalid observation type')
        if verified is not True:
            self.pending=None;self._snapshot=None;return False
        if not isinstance(timing,dict) or timing.get('schema')!='arf-route-timing/1' or timing.get('observed')!=route:
            raise ValueError('invalid timing identity')
        if timing.get('learning_eligible') is not True:
            self.pending=None;self._snapshot=None;return False
        stages=timing.get('stages_ns')
        if not isinstance(stages,dict) or set(stages)!=set(STAGES) or any(type(v) is not int or not 0<=v<=MAX_NS for v in stages.values()):
            raise ValueError('invalid timing stages')
        total=timing.get('total_ns')
        if type(total) is not int or not 0<total<=MAX_NS or total!=sum(stages.values()):
            raise ValueError('unaccounted time')
        scope,nominal=self._snapshot
        execution=max(1,stages['execution'])/1e9
        route_shift=self._learn((scope,route),log(execution/nominal))
        if auto_plan:
            overhead_shift=self._learn((scope,'overhead'),log(max(1,total-stages['execution'])/1e9))
            # A live regime shock also invalidates *unobserved* alternatives
            # in that scope; stale confidence cannot survive a verified shock.
            if route_shift or overhead_shift:
                for key in list(self._models):
                    if key[0]==scope and key[1] not in (route,'overhead'):
                        del self._models[key]
        self.pending=None;self._snapshot=None;return True

    @property
    def entries(self):
        return len(self._models)
