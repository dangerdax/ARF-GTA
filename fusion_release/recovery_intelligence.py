"""Adaptive Relay Fabric: experimental partial-feedback recovery controller.

Recommendations have no transport authority. Only a simulator may execute them.
No claim of statistical coverage: the uncertainty estimates are engineering priors.
"""
from dataclasses import dataclass
from math import exp, isfinite, log, sqrt
from collections import OrderedDict
from .policy import cost_at, validate_hints

@dataclass
class Estimate:
    count: int = 0
    mean: float = 0.
    variance: float = .04
    positive_change: float = 0.
    negative_change: float = 0.
    last: int = 0

    def add(self, residual, tick):
        residual = max(-4., min(4., residual))
        e = residual - self.mean
        self.positive_change = max(0., self.positive_change + e - .12)
        self.negative_change = max(0., self.negative_change - e - .12)
        changed = max(self.positive_change, self.negative_change) > .8
        alpha = .65 if changed else .18
        self.mean += alpha * e
        self.variance = (1-alpha)*(self.variance+alpha*e*e)
        if changed:
            self.positive_change = self.negative_change = 0.
        self.count += 1
        self.last = tick
        return changed

@dataclass(frozen=True)
class Decision:
    sequence: int
    context: str
    authorized: str
    recommended: str
    reason: str
    costs: tuple
    extra_wire: int

class RecoverySelector:
    """Bounded-memory online residual estimator and shadow recommendation budget.

    One pending decision, one outcome. The simulated observer may report the
    recommendation or authorized route; absence of verified outcome learns nothing.
    Budget: <= extra_fraction of cumulative raw bytes, plus no single candidate
    above max(raw size, baseline wire). Not a live exploration entitlement.
    """
    def __init__(self, extra_fraction=.35, contexts=64, probe_every=24):
        if not (isfinite(extra_fraction) and 0 <= extra_fraction <= 1
                and type(contexts) is int and 1 <= contexts <= 256
                and type(probe_every) is int and 8 <= probe_every <= 256):
            raise ValueError("invalid recovery settings")
        self.extra_fraction = extra_fraction
        self.context_limit = contexts
        self.probe_every = probe_every
        self.models = OrderedDict()
        self.tick = self.raw_bytes = self.extra_bytes = self.changes = 0
        self.pending = None

    def _estimate(self, context, name):
        return self.models.get((context, name))

    def _predict(self, context, name, nominal):
        m = self._estimate(context, name)
        if m is None:
            return nominal, nominal*1.75
        age = max(0, self.tick-m.last)
        # Age broadens uncertainty without assuming an unobserved route is better.
        width = min(1.1, .10 + sqrt(m.variance)/sqrt(min(m.count, 12)) + age/500)
        return nominal*exp(m.mean), nominal*exp(m.mean+width)

    def plan(self, options, baseline, size, params, context):
        if self.pending is not None:
            raise RuntimeError("close pending observation first")
        if not isinstance(context, str) or not 0 < len(context) <= 128:
            raise ValueError("invalid context")
        if type(size) is not int or size <= 0:
            raise ValueError("invalid size")
        validate_hints(*params[:2])
        if len(params)!=4 or not all(isfinite(x) and x>0 for x in params[2:]):
            raise ValueError("invalid service rates")
        options = list(options)
        if not 1 <= len(options) <= 32 or len({c.name for c in options}) != len(options):
            raise ValueError("invalid candidate set")
        by_name = {c.name:c for c in options}
        if baseline.name not in by_name or by_name[baseline.name] != baseline:
            raise ValueError("baseline not in candidate set")
        if any(not isinstance(c.name,str) or not 0<len(c.name)<=64 or
               any(type(v) is not int or v<0 for v in
                   (c.wire,c.requests,c.compressed,c.base_scan)) for c in options):
            raise ValueError("invalid candidate")
        pred = {c.name:cost_at(c,size,params) for c in options}
        if not all(isfinite(v) and v>0 for v in pred.values()):
            raise ValueError("invalid nominal costs")
        self.tick += 1
        self.raw_bytes += size
        budget = int(self.raw_bytes*self.extra_fraction)-self.extra_bytes
        eligible = [c for c in options if c.wire<=max(size,baseline.wire)
                    and max(0,c.wire-baseline.wire)<=budget]
        bounds = {c.name:self._predict(context,c.name,pred[c.name]) for c in eligible}
        best = min(eligible,key=lambda c:(bounds[c.name][1],c.wire,c.name))
        selected = baseline
        reason = 'baseline'
        base_mean = bounds[baseline.name][0]
        if best.name != baseline.name and bounds[best.name][1] < .92*base_mean:
            selected,reason = best,'recovery'
        # Bounded shadow probes learn stale/unseen alternatives near predicted best.
        if self.tick%self.probe_every == 0:
            probes = [c for c in eligible if c.name!=selected.name and
                      pred[c.name] <= 1.4*pred[baseline.name] and
                      bounds[c.name][0] <= 1.6*max(base_mean,bounds[selected.name][0])]
            if probes:
                def priority(c):
                    m=self._estimate(context,c.name)
                    return (m.last if m else -1,c.name)
                selected,reason=min(probes,key=priority),'probe'
        extra=max(0,selected.wire-baseline.wire)
        # Reserve even if no observation comes back: conservative cumulative cap.
        self.extra_bytes+=extra
        self.pending=Decision(self.tick,context,baseline.name,selected.name,reason,
                              tuple(sorted(pred.items())),extra)
        return self.pending

    def observe(self, decision, route, seconds, verified):
        if decision is not self.pending or decision is None:
            raise ValueError("stale or foreign decision")
        if route not in (decision.authorized,decision.recommended):
            raise ValueError("unobserved route")
        if verified is not True:
            self.pending=None
            return False
        if not isfinite(seconds) or seconds<=0:
            raise ValueError("invalid duration")
        pred=dict(decision.costs)[route]
        key=(decision.context,route)
        if key not in self.models:
            if len(self.models)>=self.context_limit:
                self.models.popitem(last=False)
            self.models[key]=Estimate()
        self.models.move_to_end(key)
        changed=self.models[key].add(log(seconds)-log(pred),self.tick)
        self.changes+=int(changed)
        self.pending=None
        return changed
