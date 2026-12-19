#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stddef.h>
typedef struct {uint64_t sum;uint32_t min,max,over,p,q;} T;
typedef struct {uint32_t key[4],valid;T v;} Memo;
typedef struct {uint32_t owner,last; T v[8];} Slot;
typedef struct {
 uint32_t n,m,cap,mode,epoch,resident,peak,op,threshold,allow_memo,memo_cap,compact;
 uint32_t *raw,*dirty,*last,*leaf_p;
 T* tree; Slot* slots; uint64_t *bits; Memo*memo; uint64_t peak_bytes,memo_lookups,memo_hits,memo_on,memo_off,leaf_transforms;
 uint64_t bytes,leaves,joins,rebuilds,promotions,evictions,hits;
} A;
static uint32_t rot(uint32_t x,unsigned k){return(x<<k)|(x>>(32u-k));}
static uint32_t mix(uint32_t x){x^=x>>16;x*=UINT32_C(0x7feb352d);x^=x>>15;x*=UINT32_C(0x846ca68b);return x^(x>>16);}
static uint32_t transform(A*a,uint32_t x){uint32_t y=x;for(unsigned i=0;i<8;i++)y=mix(y+UINT32_C(0x9e3779b9)+i);a->leaf_transforms++;return y;}
static T leaf(A*a,uint32_t i){uint32_t x=a->raw[i],y=0,z=0;if(a->op){y=a->leaf_p?a->leaf_p[i]:transform(a,x);z=rot(x^y,11);}a->leaves++;return(T){x,x,x,x>=a->threshold,y,z};}
static T join(A*a,T x,T y){uint32_t p=0,q=0;if(a->op){uint32_t c=mix((uint32_t)x.sum^rot((uint32_t)y.sum,7)^x.p^y.q),l=mix(x.p+c+rot(y.q,3)),r=mix(y.p+c+rot(x.q,13));p=l^rot(r,5);q=x.q+y.q+c+l+r;}a->joins++;return(T){x.sum+y.sum,x.min<y.min?x.min:y.min,x.max>y.max?x.max:y.max,x.over+y.over,p,q};}
static int same(T a,T b){return a.sum==b.sum&&a.min==b.min&&a.max==b.max&&a.over==b.over&&a.p==b.p&&a.q==b.q;}
static uint32_t keyhash(const uint32_t*k){return mix(k[0]^rot(k[1],7)^rot(k[2],13)^rot(k[3],21));}
static int equal(const uint32_t*a,const uint32_t*b){return a[0]==b[0]&&a[1]==b[1]&&a[2]==b[2]&&a[3]==b[3];}
static void select_memo(A*a){
 if(!a->allow_memo||!a->op)return;
 uint32_t sample[64][4],valid[64]={0},hits=0;
 for(uint32_t k=0;k<64&&k<a->n/4;k++){uint32_t g=(k*UINT32_C(2654435761)+a->epoch*17u)&(a->n/4-1);uint32_t*p=a->raw+4*g,i=keyhash(p)&63;
  if(valid[i]&&equal(sample[i],p))hits++;else{memcpy(sample[i],p,16);valid[i]=1;}}
 if(hits>=16&&!a->memo){if(a->leaf_p){free(a->leaf_p);a->leaf_p=NULL;a->bytes-=(uint64_t)a->n*4;}a->memo=calloc(a->memo_cap,sizeof(Memo));if(a->memo){a->bytes+=(uint64_t)a->memo_cap*sizeof(Memo);if(a->bytes>a->peak_bytes)a->peak_bytes=a->bytes;a->memo_on++;}}
 else if(hits<16&&a->memo){free(a->memo);a->memo=NULL;a->bytes-=(uint64_t)a->memo_cap*sizeof(Memo);a->memo_off++;}
}
static void sync_leaf_store(A*a,int cold){
 if(!a->op||!a->compact||a->memo)return;
 if(!a->leaf_p){
  a->leaf_p=malloc((size_t)a->n*4);if(!a->leaf_p)return;
  a->bytes+=(uint64_t)a->n*4;if(a->bytes>a->peak_bytes)a->peak_bytes=a->bytes;
  for(uint32_t i=0;i<a->n;i++){a->leaf_p[i]=transform(a,a->raw[i]);}return;
 }
 if(cold)return;
 uint32_t lo=a->m,hi=2*lo,first=lo>>6,last=(hi-1)>>6;
 for(uint32_t wi=first;wi<=last;wi++){
  uint64_t mask=UINT64_MAX;if(wi==first)mask&=UINT64_MAX<<(lo&63);if(wi==last&&(hi&63))mask&=(UINT64_C(1)<<(hi&63))-1;
  uint64_t x=a->bits[wi]&mask;while(x){unsigned k=(unsigned)__builtin_ctzll(x);x&=x-1;uint32_t g=wi*64+k-lo,dirty=a->dirty[g];
   while(dirty){unsigned pos=(unsigned)__builtin_ctz(dirty);dirty&=dirty-1;uint32_t j=32*g+pos;a->leaf_p[j]=transform(a,a->raw[j]);}
  }
 }
}
static T local(A*a,uint32_t start,uint32_t len){
 if(!a->op){T v={0,UINT32_MAX,0,0,0,0};for(uint32_t i=0;i<len;i++){uint32_t x=a->raw[start+i];v.sum+=x;if(x<v.min)v.min=x;if(x>v.max)v.max=x;v.over+=x>=a->threshold;}a->leaves+=len;return v;}
 if(len==1)return leaf(a,start);
 Memo*m=NULL;const uint32_t*k=a->raw+start;
 if(len==4&&a->memo){m=&a->memo[keyhash(k)&(a->memo_cap-1)];a->memo_lookups++;if(m->valid&&equal(m->key,k)){a->memo_hits++;return m->v;}}
 uint32_t h=len/2;T l=local(a,start,h),r=local(a,start+h,h),v=join(a,l,r);
 if(m){memcpy(m->key,k,16);m->valid=1;m->v=v;}
 return v;
}
static T merge8(A*a,T*v){T t[4];for(unsigned i=0;i<4;i++)t[i]=join(a,v[2*i],v[2*i+1]);T l=join(a,t[0],t[1]),r=join(a,t[2],t[3]);return join(a,l,r);}
static uint32_t submask(uint32_t mask){uint32_t v=mask|(mask>>1);v|=v>>2;return v&UINT32_C(0x11111111);}
static T cell(A*a,uint32_t j,int global){
 uint32_t mask=a->dirty[j];uint32_t sub=submask(mask);unsigned count=(unsigned)__builtin_popcount(sub);
 Slot*s=a->cap?&a->slots[j%a->cap]:NULL;
 int resident=s&&s->owner==j+1;
 if(!resident&&!global&&s&&a->last[j]&&a->epoch-a->last[j]<=4&&count<=4&&(!s->owner||a->epoch-s->last>2)){
  if(s->owner)a->evictions++;else{a->resident++;if(a->resident>a->peak)a->peak=a->resident;}
  s->owner=j+1;resident=1;a->promotions++;
  for(unsigned i=0;i<8;i++)s->v[i]=local(a,j*32+i*4,4);
  s->last=a->epoch;
 }else if(resident){
  if(mask)a->hits++;
  if(global||count>4)sub=UINT32_C(0x11111111);
  while(sub){unsigned pos=(unsigned)__builtin_ctz(sub);sub&=sub-1;s->v[pos/4]=local(a,j*32+pos,4);}
  if(mask)s->last=a->epoch;
 }
 if(mask)a->last[j]=a->epoch;
 a->dirty[j]=0;
 return resident?merge8(a,s->v):local(a,j*32,32);
}
static void full(A*a){a->rebuilds++;for(uint32_t j=0;j<a->m;j++)a->tree[a->m+j]=cell(a,j,1);for(uint32_t j=a->m-1;j;j--)a->tree[j]=join(a,a->tree[2*j],a->tree[2*j+1]);}
static void mark(A*a,uint32_t j){a->bits[j>>6]|=UINT64_C(1)<<(j&63);}
static void prop(A*a){
 unsigned phase=a->mode?(a->epoch&3u):0u,rev=a->mode?((a->epoch/4)&1u):0u;
 for(uint32_t lo=a->m;lo;lo>>=1){uint32_t hi=2*lo,first=lo>>6,last=(hi-1)>>6,nw=last-first+1,start=phase*nw/4;int changed=0;
  for(uint32_t t=0;t<nw;t++){uint32_t off=start+t;if(off>=nw)off-=nw;uint32_t wi=first+off;uint64_t mask=UINT64_MAX;
   if(wi==first)mask&=UINT64_MAX<<(lo&63);
   if(wi==last&&(hi&63))mask&=(UINT64_C(1)<<(hi&63))-1;
   uint64_t x=a->bits[wi]&mask;a->bits[wi]&=~mask;
   while(x){unsigned k=rev?63u-(unsigned)__builtin_clzll(x):(unsigned)__builtin_ctzll(x);x^=UINT64_C(1)<<k;uint32_t j=wi*64+k;
    T v=lo==a->m?cell(a,j-lo,0):join(a,a->tree[2*j],a->tree[2*j+1]);
    if(!same(a->tree[j],v)){a->tree[j]=v;if(j>1){mark(a,j/2);changed=1;}}
   }
  }
  if(!changed)break;
 }
}
void adaptive_free(A*a){if(!a)return;free(a->raw);free(a->tree);free(a->dirty);free(a->last);free(a->slots);free(a->bits);free(a->memo);free(a->leaf_p);free(a);}
A* adaptive_new(uint32_t n,uint32_t cap,uint32_t mode,uint32_t op,uint32_t threshold,uint32_t allow_memo,uint32_t compact,const uint32_t*raw){
 if(!raw||n<128||n>(1u<<24)||(n&(n-1))||cap>n/32||mode>1||op>1||allow_memo>1||compact>1)return NULL;
 A*a=calloc(1,sizeof(*a));if(!a)return NULL;a->n=n;a->m=n/32;a->cap=cap;a->mode=mode;a->op=op;a->threshold=threshold;a->allow_memo=allow_memo;a->compact=compact;a->memo_cap=n/128;
 uint32_t m=a->m;size_t words=((size_t)2*m+63)/64;
 a->bytes=sizeof(*a)+(uint64_t)n*4+(uint64_t)2*m*sizeof(T)+(uint64_t)m*8+(uint64_t)cap*sizeof(Slot)+words*8;
 a->raw=malloc((size_t)n*4);a->tree=calloc((size_t)2*m,sizeof(T));a->dirty=calloc(m,4);a->last=calloc(m,4);a->slots=cap?calloc(cap,sizeof(Slot)):NULL;a->bits=calloc(words,8);
 if(!a->raw||!a->tree||!a->dirty||!a->last||(cap&&!a->slots)||!a->bits){adaptive_free(a);return NULL;}
 memcpy(a->raw,raw,(size_t)n*4);a->peak_bytes=a->bytes;select_memo(a);sync_leaf_store(a,1);full(a);return a;
}
int adaptive_update(A*a,uint32_t k,const uint32_t*idx,const uint32_t*val){
 if(!a||k>a->n||(k&&(!idx||!val)))return -1;
 for(uint32_t i=0;i<k;i++)if(idx[i]>=a->n)return -2;
 if(a->epoch==UINT32_MAX)return -3;
 a->epoch++;uint32_t count=0;
 for(uint32_t i=0;i<k;i++){uint32_t j=idx[i];if(a->raw[j]==val[i])continue;a->raw[j]=val[i];uint32_t g=j>>5;if(!a->dirty[g]){count++;mark(a,a->m+g);}a->dirty[g]|=UINT32_C(1)<<(j&31);}
 if(!count)return 0;
 if((a->epoch&3u)==0&&k>=a->n/32)select_memo(a);
 sync_leaf_store(a,0);
 if(count>3*a->m/4){full(a);memset(a->bits,0,((size_t)2*a->m+63)/64*8);}else prop(a);
 return 0;
}
int adaptive_query(const A*a,uint32_t k,const uint32_t*nodes,uint64_t*out){
 if(!a||(k&&(!nodes||!out)))return -1;
 for(uint32_t i=0;i<k;i++)if(!nodes[i]||nodes[i]>=2*a->m)return -2;
 for(uint32_t i=0;i<k;i++){T t=a->tree[nodes[i]];out[6*i]=t.sum;out[6*i+1]=t.min;out[6*i+2]=t.max;out[6*i+3]=t.over;out[6*i+4]=t.p;out[6*i+5]=t.q;}return 0;
}
void adaptive_stats(const A*a,uint64_t*out){out[0]=a->bytes;out[1]=a->leaves;out[2]=a->joins;out[3]=a->rebuilds;out[4]=a->epoch;out[5]=a->promotions;out[6]=a->evictions;out[7]=a->hits;out[8]=a->peak;out[9]=a->cap;out[10]=a->peak_bytes;out[11]=a->memo_lookups;out[12]=a->memo_hits;out[13]=a->memo_on;out[14]=a->memo_off;out[15]=a->memo?1:0;out[16]=a->leaf_transforms;out[17]=a->leaf_p?1:0;}
