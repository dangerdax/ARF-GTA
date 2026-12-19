import json,statistics,sys
from collections import defaultdict,Counter
from pathlib import Path
allr=json.loads(Path(sys.argv[1]).read_text())['records'];r=[x for x in allr if x['split']=='synthetic'];host=[x for x in allr if x['split']=='host'];g=defaultdict(list)
for x in r:g[x['n'],x['op'],x['kind'],x['method']].append(x)
metrics=('peak_heap_bytes','end_heap_bytes','leaves','joins','rebuilds','promotions','evictions','memo_lookups','memo_hits','memo_on','memo_off','leaf_transforms','escapes','memo32_lookups','memo32_hits','allocation_denials')
med={}
for k,v in g.items():
 assert len(v)==3
 for a in (*metrics,'hashes'):assert all(x[a]==v[0][a] for x in v),(k,a)
 med[k]={a:v[0][a] for a in metrics};med[k].update({a:statistics.median(x[a] for x in v) for a in ('cpu_ns','wall_ns')})
cases=sorted(set(k[:-1] for k in med));methods=sorted(set(k[-1] for k in med));convs=[m for m in methods if not m.startswith(('q5_','v4_','v5_','v6_'))];q='q5_auto'
for c in cases:assert len({tuple(g[c+(m,)][0]['hashes']) for m in methods})==1
def sm(cs):
 d={m:{a:sum(med[c+(m,)][a] for c in cs) if all(med[c+(m,)][a] is not None for c in cs) else None for a in (*metrics,'cpu_ns','wall_ns')} for m in methods}
 d['best_conventional']={a:sum(min(med[c+(m,)][a] for m in convs) for c in cs) for a in ('cpu_ns','wall_ns','peak_heap_bytes')}
 d['best_budgeted_conventional']={'cpu_ns':sum(min(med[c+(m,)]['cpu_ns'] for m in convs if med[c+(m,)]['peak_heap_bytes']<=med[c+(q,)]['peak_heap_bytes']) for c in cs)}
 d['best_cpu_heap_product']={m:sum(med[c+(m,)]['cpu_ns']*med[c+(m,)]['peak_heap_bytes'] for c in cs) for m in methods}
 d['best_cpu_heap_product']['best_conventional']=sum(min(med[c+(m,)]['cpu_ns']*med[c+(m,)]['peak_heap_bytes'] for m in convs) for c in cs)
 return d
overall=sm(cases);byop={str(o):sm([c for c in cases if c[1]==o]) for o in (0,1)}
bykind={f'{op}:{k}':sm([c for c in cases if c[1]==op and c[2]==k]) for op in (0,1) for k in sorted({c[2] for c in cases})}
sparse=sm([c for c in cases if c[2]=='sparse'])
def pct(s,m,a='cpu_ns'):return 100*(s[q][a]/s[m][a]-1)
gates=dict(exact=len(r)*13==12168,cpu15=pct(overall,'best_conventional')<=-15,heap15=pct(overall,'best_conventional','peak_heap_bytes')<=-15,class_nonregression=all(pct(s,'best_conventional')<=10 for s in bykind.values()),tradeoff=pct(overall,'full','peak_heap_bytes')<=-25 and pct(sparse,'dense128')<=-25)
hostsummary={m:{'median_cpu_ns':statistics.median(x['cpu_ns'] for x in host if x['method']==m),'peak_heap_bytes':next(x['peak_heap_bytes'] for x in host if x['method']==m)} for m in methods};assert len({tuple(x['hashes']) for x in host})==1
output=dict(host_snapshots=len(host)*13,host_summary=hostsummary,snapshots=len(r)*13,q5_snapshots=sum(x['method']==q for x in r)*13,overall=overall,byop=byop,bykind=bykind,gates=gates)
Path(sys.argv[2]).write_text(json.dumps(output,indent=2))
print('snapshots',output['snapshots'],'Q5',output['q5_snapshots'])
for m,v in overall.items():
 if 'cpu_ns' in v:print(m,round(v['cpu_ns']/1e9,5),v.get('peak_heap_bytes'),v.get('memo_hits'),v.get('memo_on'),v.get('memo_off'))
for k,s in bykind.items():print(k,'vs auto_flat',round(pct(s,'auto_flat'),2),'vs memo4',round(pct(s,'q5_memo4'),2),'vs strongest',round(pct(s,'best_conventional'),2),'memo hits',s[q]['memo_hits'])
print('gates',gates);print('host snapshots',len(host)*13,'host median',hostsummary);print('vs previous',pct(overall,'v5_hybrid'),pct(overall,'v5_hybrid','peak_heap_bytes'),'vs flat',pct(overall,'auto_flat'),'vs budgeted',pct(overall,'best_budgeted_conventional'))
print('overall vs strongest',pct(overall,'best_conventional'),pct(overall,'best_conventional','peak_heap_bytes'),'vs full heap',pct(overall,'full','peak_heap_bytes'),'sparse vs dense',pct(sparse,'dense128'))
