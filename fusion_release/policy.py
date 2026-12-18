"""Explainable release/2 transport selection using signed sizes and local overlap.

Network and local service rates are configured priors or prior verified observations.
Cost terms are provisional, bounded engineering priors, not a trained model.
"""
from dataclasses import dataclass
import math
import time
from .chunks import BLOCK,iterate,sha

STRATEGIES=('auto','whole','whole-zstd','fixed','cdc','fixed-zstd','cdc-zstd','reference-zstd','segmented-reference','window-reference')
CPU_REBUILD=350*BLOCK
CPU_DECODE=600*BLOCK
BATCH=8*BLOCK

@dataclass
class Candidate:
    name:str
    wire:int
    requests:int
    raw_network:int
    score:float
    local:dict
    staged:dict
    compressed:int=0
    base_scan:int=0

def validate_hints(link_mbps,rtt_ms):
    if not all(isinstance(x,(int,float)) and math.isfinite(x) for x in (link_mbps,rtt_ms)) or not .1<=link_mbps<=100000 or not 0<=rtt_ms<=5000:
        raise ValueError('network prior outside bounds')

def _sources(rows,method,partial,resuming,previous,state,prior_inventory):
    needed={r[2] for r in rows};local={};staged={}
    if previous is not None:
        if prior_inventory is not None:
            for off,n,h in prior_inventory[method]:
                if h in needed:local[h]=off
        else:
            for off,data in iterate(previous,method):
                h=sha(data)
                if h in needed:local[h]=off
    if resuming:
        for off,n,h in rows:
            partial.seek(off);data=partial.read(n)
            if len(data)==n and sha(data)==h:staged[h]=off
    # Presence is only a cost hint; execution rehashes all cached bytes.
    cached={h for _,n,h in rows if h not in local and h not in staged and n<=state.quota and state.has(h,n)} if state.quota else set()
    return local,staged,cached

def _cost(rows,lengths,available):
    seen=set(available);wire=raw=compressed=requests=0;batch_raw=0
    for (off,n,h),encoded in zip(rows,lengths):
        if h in seen:
            batch_raw=0;continue
        if not batch_raw or batch_raw+n>BATCH:
            requests+=1;batch_raw=0
        batch_raw+=n;wire+=encoded;raw+=n
        if encoded<n:compressed+=n
        seen.add(h)
    return wire,requests,raw,compressed

def cost_at(c,size,params):
    link,rtt,rebuild,decode=params
    delta=not c.name.startswith('whole')
    return c.wire/(link*1e6/8)+c.requests*(rtt/1000+(.001 if delta else 0))+ (size/rebuild if delta else 0)+c.compressed/decode+c.base_scan/rebuild

def select(options,cost):
    raw=next(c for c in options if c.name=='whole')
    whole=min((c for c in options if c.name.startswith('whole')),key=lambda c:(cost(c),c.wire))
    if whole is not raw and cost(whole)>cost(raw)*.97:whole=raw
    chosen=min(options,key=lambda c:(cost(c),c.wire))
    if chosen.name.startswith('whole') or cost(chosen)>cost(whole)*.92:return whole
    return chosen

def guarded_selection(options,size,measured,configured):
    baseline=select(options,lambda c:cost_at(c,size,configured))
    nominal=select(options,lambda c:cost_at(c,size,measured))
    # Conservative stress scenarios, not probabilistic link prediction.
    slow=max(.1,min(measured[0],configured[0])/4)
    high_delay=min(5000,max(measured[1],configured[1],20)*2)
    scenarios=(configured,(slow,high_delay,configured[2],configured[3]),
               (max(.1,min(measured[0],configured[0])),high_delay,configured[2],configured[3]))
    # Choose only a measured improvement that does not materially increase
    # predicted wire bytes or adverse-scenario cost versus static policy.
    eligible=[c for c in options if c.wire*100<=baseline.wire*110 and
              all(cost_at(c,size,p)<=1.05*cost_at(baseline,size,p) for p in scenarios)]
    proposed=min(eligible,key=lambda c:(cost_at(c,size,measured),c.wire))
    chosen=proposed if cost_at(proposed,size,measured)<=.95*cost_at(baseline,size,measured) else baseline
    return chosen,{'static_candidate':baseline.name,'unguarded_candidate':nominal.name,
                   'selected':chosen.name,'predicted_static_bytes':baseline.wire,
                   'predicted_selected_bytes':chosen.wire,'eligible':[c.name for c in eligible],
                   'adverse_cost_ratios':[round(cost_at(chosen,size,p)/cost_at(baseline,size,p),6) for p in scenarios]}

def guard_segments(chosen,options,size,params,manifest_header_ns):
    """Low observed header latency challenges a high configured latency prior.

    Header timing is not a payload-rate estimate. Stress the decision at fast
    local rates; suppress only speculative segmented selection, not conventional
    routes. A low-RTT bandwidth-constrained path may sacrifice byte savings.
    """
    if chosen.name!='segmented-reference' or params[1]<10 or not 0<manifest_header_ns<=8_000_000:
        return chosen,None
    conventional=[c for c in options if c.name!='segmented-reference']
    fallback=select(conventional,lambda c:cost_at(c,size,params))
    fast=(max(params[0],1000),0,params[2],params[3])
    ratio=cost_at(chosen,size,fast)/cost_at(fallback,size,fast)
    selected=fallback if ratio>1.05 else chosen
    return selected,{'manifest_header_ms':manifest_header_ns/1e6,'fast_stress_ratio':ratio,
        'selected':selected.name,'reason':'low-latency-fast-stress'}

def guard_windows(chosen,options,size,params,manifest_header_ns):
    """Low header latency is ambiguous: stress against fast-path alternatives.
    Window route must beat the actual-prior conventional route AND not exceed
    fast-stress costs. No inference of throughput from tiny headers.
    """
    if chosen.name!='window-reference':return chosen,None
    header_ms=manifest_header_ns/1e6
    uncertain=(not manifest_header_ns or header_ms<=min(30,max(12,params[1]*1.25)))
    if not uncertain:return chosen,{'manifest_header_ms':header_ms,'selected':chosen.name,'reason':'higher-observed-header'}
    conventional=[c for c in options if c.name!='window-reference']
    fallback=select(conventional,lambda c:cost_at(c,size,params))
    fast=(max(params[0],1000),0,params[2],params[3])
    fastest=select(conventional,lambda c:cost_at(c,size,fast))
    denom=cost_at(fastest,size,fast)
    ratio=cost_at(chosen,size,fast)/max(denom,1e-9)
    selected=fallback if ratio>1.05 else chosen
    return selected,{'manifest_header_ms':header_ms,'fast_stress_ratio':ratio,'selected':selected.name,
                     'reason':'uncertain-low-latency-fast-stress'}

def choose(m,partial,resuming,previous,state,strategy,link_mbps,rtt_ms,prior_inventory=None,*,rebuild_bps=CPU_REBUILD,decode_bps=CPU_DECODE,reference_ready=False,segment_candidate=None):
    validate_hints(link_mbps,rtt_ms)
    if not all(isinstance(x,(int,float)) and math.isfinite(x) and BLOCK<=x<=4000*BLOCK for x in (rebuild_bps,decode_bps)):
        raise ValueError("invalid local service rates")
    if strategy not in STRATEGIES:raise ValueError('unknown delivery strategy')
    started=time.perf_counter_ns()
    rate=link_mbps*1e6/8;rtt=rtt_ms/1000
    size=m['size'];enc=m.get('encodings',{})
    options=[Candidate('whole',size,1,size,size/rate+rtt,{}, {})]
    if 'whole' in enc:
        n=enc['whole']['size']
        options.append(Candidate('whole-zstd',n,1,size,n/rate+rtt+size/decode_bps,{},{},size))
    whole=min(options,key=lambda c:(c.score,c.wire))
    # Whole compression must pay for decoder CPU and provide a margin.
    if whole.name!='whole' and whole.score>options[0].score*.97:whole=options[0]
    if reference_ready:
        info=m['reference'];n=info['size']
        options.append(Candidate('reference-zstd',n,1,size,n/rate+rtt+.001+size/rebuild_bps+size/decode_bps,{},{},size))
    if segment_candidate is not None:
        segment_candidate.score=cost_at(segment_candidate,size,(link_mbps,rtt_ms,rebuild_bps,decode_bps))
        options.append(segment_candidate)
    if strategy in ('segmented-reference','window-reference'):
        if segment_candidate is None or segment_candidate.name!=strategy:raise ValueError('requested reference mode unavailable')
        return segment_candidate,options,time.perf_counter_ns()-started
    if strategy=='reference-zstd':
        if not reference_ready:raise ValueError('no exact signed reference base available')
        return options[-1],options,time.perf_counter_ns()-started
    if strategy.startswith('whole'):
        option=next((x for x in options if x.name==strategy),None)
        if option is None:raise ValueError('requested encoded whole representation unavailable')
        return option,options,time.perf_counter_ns()-started
    # Cold path: do not spend extra scans or per-range flushes with no local reuse.
    if strategy=='auto' and previous is None and not resuming and not any(state.objects.iterdir()):
        # No previous artifact does not imply no reuse: identical raw chunks
        # inside one file can be fetched once and reconstructed locally. Cheap
        # signed digest repetition detection avoids unnecessary scans otherwise.
        repeated=any(len({row[2] for row in rows})<len(rows) for rows in m['layouts'].values())
        if not repeated or (whole.name=='whole-zstd' and whole.wire*100<=size):
            return whole,options,time.perf_counter_ns()-started
    # With no trusted local inventory, very small whole representations or
    # a cheap whole transfer can finish before an additional scan+rebuild.
    # These are conservative provisional priors; resumed partials are exempt.
    if strategy=='auto' and not resuming and prior_inventory is None and not reference_ready and segment_candidate is None:
        if whole.name=='whole-zstd' and whole.wire*100<=size:
            return whole,options,time.perf_counter_ns()-started
        if previous is not None and not any(state.objects.iterdir()):
            previous.seek(0,2);previous_size=previous.tell()
            if whole.score<=rtt+(previous_size+size)/rebuild_bps:
                return whole,options,time.perf_counter_ns()-started
    methods=('fixed','cdc') if strategy=='auto' else (strategy.split('-')[0],)
    for method in methods:
        rows=m['layouts'][method]
        local,staged,cached=_sources(rows,method,partial,resuming,previous,state,prior_inventory)
        seen=set(local)|set(staged)|cached
        encodings=[(method,[row[1] for row in rows])]
        if method in enc:encodings.append((method+'-zstd',enc[method]['lengths']))
        for name,lengths in encodings:
            wire,requests,raw,compressed=_cost(rows,lengths,seen)
            score=wire/rate+requests*(rtt+.001)+size/rebuild_bps+compressed/decode_bps
            options.append(Candidate(name,wire,requests,raw,score,local,staged,compressed))
        if strategy=='auto' and method=='fixed' and not resuming and previous is not None and prior_inventory is None and not reference_ready and segment_candidate is None:
            best=min(options,key=lambda c:(c.score,c.wire))
            # If fixed is already faster than even a no-network CDC scan plus
            # rebuild, avoid a second full local scan. Never suppress forced CDC.
            if best.name.startswith('fixed') and best.score<=size/rebuild_bps*1.5:
                break
    if strategy!='auto':
        chosen=next((x for x in options if x.name==strategy),None)
        if chosen is None:raise ValueError('requested encoded layout unavailable')
    else:
        chosen=min(options,key=lambda c:(c.score,c.wire))
        if not chosen.name.startswith('whole') and chosen.score>whole.score*.92:chosen=whole
        elif chosen.name.startswith('whole'):chosen=whole
    return chosen,options,time.perf_counter_ns()-started

def explain(chosen,options,elapsed,link,rtt,prior_inventory=None):
    return {'selected':chosen.name,'link_mbps_prior':link,'rtt_ms_prior':rtt,
            'planning_ns':elapsed,'prior_inventory_hint':prior_inventory is not None,'candidate_estimates':[{'strategy':x.name,'body_bytes':x.wire,'requests':x.requests,
            'score_seconds':round(x.score,6)} for x in options]}
