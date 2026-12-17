// Standalone Node.js worker. JSON line protocol on stdin/stdout.
// Contract: integer observations, ASCII IDs and scope; results are exact for bounded integers.
import { createInterface } from 'node:readline';
import { createHash } from 'node:crypto';
function canonical(o) {
  if (o === null || typeof o !== 'object') return JSON.stringify(o);
  if (Array.isArray(o)) return '['+o.map(canonical).join(',')+']';
  return '{'+Object.keys(o).sort().map(k=>JSON.stringify(k)+':'+canonical(o[k])).join(',')+'}';
}
function hash(s){return createHash('sha256').update(s).digest('hex')}
function ascii(s){return typeof s==='string' && /^[\x20-\x7e]+$/.test(s)}
function summarize(r) {
  if(r.op!=='summary.v1' || !Array.isArray(r.events) || !r.events.length || !ascii(r.scope)) throw Error('invalid request');
  const keys=['detail','id','node','scope','seq','type','value'];
  const ids=new Set();
  let total=0,min=Infinity,max=-Infinity,alerts=0;
  const leaves=[];
  for(const e of r.events){
    if(!e || canonical(Object.keys(e).sort())!==canonical(keys) || e.scope!==r.scope || e.type!=='observation.v1' ||
       !ascii(e.id)||!ascii(e.detail)||e.detail.length>65536|| !Number.isSafeInteger(e.value)||Math.abs(e.value)>1000000||
       !Number.isSafeInteger(e.seq)||e.seq<0|| !Number.isSafeInteger(e.node)||e.node<0||ids.has(e.id)) throw Error('invalid or duplicate observation');
    ids.add(e.id); total+=e.value; min=Math.min(min,e.value); max=Math.max(max,e.value); alerts+=+(e.value>=900);
    if(!Number.isSafeInteger(total)) throw Error('unsafe sum');
    leaves.push([e.id,hash(canonical(e))]);
  }
  leaves.sort((a,b)=>a[0]<b[0]?-1:(a[0]>b[0]?1:0));
  return {type:'summary.v1',scope:r.scope,count:ids.size,sum:total,min,max,alerts,threshold:900,manifest_sha256:hash(canonical(leaves)),schema:'summary.v1'};
}
const lines=createInterface({input:process.stdin,crlfDelay:Infinity});
for await (const line of lines){
  try{console.log(JSON.stringify({ok:true,result:summarize(JSON.parse(line))}))}
  catch(e){console.log(JSON.stringify({ok:false,error:'invalid_request'}))}
}
