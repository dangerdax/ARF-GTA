"""Experimental shadow-only route intelligence. No execution authority."""
from dataclasses import dataclass
from collections import defaultdict, deque
from math import isfinite, log, exp, ceil
from .policy import cost_at

@dataclass(frozen=True)
class Observation:
    route: str
    context: str
    predicted: float
    actual: float
    verified: bool

class ShadowSelector:
    def __init__(self, capacity=128, minimum=24, margin=.10):
        if not 24<=minimum<=capacity<=4096 or not 0<margin<1:
            raise ValueError('invalid calibration settings')
        self.capacity, self.minimum, self.margin=capacity,minimum,margin
        self.history=defaultdict(lambda: deque(maxlen=capacity))
    def observe(self, o):
        if not o.verified: return False
        if not all(isfinite(v) and v>0 for v in (o.predicted,o.actual)):
            raise ValueError('invalid observation')
        key=(o.context,o.route)
        if key not in self.history and len(self.history)>=256: return False
        self.history[key].append(log(o.actual)-log(o.predicted))
        return True
    def bounds(self, context, route, nominal):
        h=self.history.get((context,route),())
        if len(h)<self.minimum: return None
        s=sorted(h); n=len(s)
        # Empirical envelope, not a distribution-free coverage guarantee.
        if abs(sum(list(h)[-8:])/8-s[n//2])>log(1.25): return None
        lo,hi=s[max(0,int(.05*n)-1)],s[min(n-1,ceil(.95*n))]
        if max(abs(lo),abs(hi))>log(100): return None
        return nominal*exp(lo),nominal*exp(hi)
    def evaluate(self, options, baseline, size, params, context):
        options=list(options)
        if not any(c.name==baseline.name for c in options): raise ValueError('missing baseline')
        if len({c.name for c in options})!=len(options): raise ValueError('duplicate route')
        scenarios=[params,(max(.1,params[0]/4),min(5000,params[1]*2),params[2],params[3]),(min(100000,params[0]*4),params[1]/2,params[2]/2,params[3]/2)]
        costs={c.name:[cost_at(c,size,p) for p in scenarios] for c in options}
        if not all(isfinite(v) and v>=0 for values in costs.values() for v in values): raise ValueError('invalid costs')
        bounds={c.name:self.bounds(context,c.name,costs[c.name][0]) for c in options}
        base=bounds[baseline.name]; eligible=[]
        for c in options:
            b=bounds[c.name]
            if c.name!=baseline.name and base and b and b[1]<base[0]*(1-self.margin) and c.wire<=baseline.wire*1.10 and all(x<=y*1.05 for x,y in zip(costs[c.name],costs[baseline.name])):
                eligible.append(c.name)
        recommendation=min(eligible,key=lambda n:(bounds[n][1],n)) if eligible else baseline.name
        return dict(executed=baseline.name,recommended=recommendation,mode='shadow',costs=costs,bounds=bounds,eligible=eligible)
