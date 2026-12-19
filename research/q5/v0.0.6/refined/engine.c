#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stddef.h>
typedef struct {uint64_t sum;uint32_t min,max,over,p,q;} T;
typedef struct {uint32_t key[4],valid;T v;} M4;
typedef struct {uint32_t key[32],valid;T v;} M32;
typedef struct {uint32_t owner,last;T v[4];} Slot;
typedef struct {
 uint32_t n,m,group,shift,cap,phase,epoch,resident,peak,op,threshold,allow_memo,compact,escape,hier;
 uint32_t cap4,cap32,*raw,*last,*leaf_p;
 uint8_t *dirty;
 T *tree;Slot *slots;uint64_t *bits;M4 *memo4;M32 *memo32;
 uint64_t budget,bytes,peak_bytes,leaves,joins,rebuilds,promotions,evictions,hits,memo_lookups,memo_hits,memo_on,memo_off,leaf_transforms,escapes,look32,hit32,denied;
} A;
static uint32_t rot(uint32_t x,unsigned k){return(x<<k)|(x>>(32u-k));}
static uint32_t mix(uint32_t x){x^=x>>16;x*=UINT32_C(0x7feb352d);x^=x>>15;x*=UINT32_C(0x846ca68b);return x^(x>>16);}
static uint32_t transform(A*a,uint32_t x){uint32_t y=x;for(unsigned i=0;i<8;i++)y=mix(y+UINT32_C(0x9e3779b9)+i);a->leaf_transforms++;return y;}
static T leaf(A*a,uint32_t i){uint32_t x=a->raw[i],y=0,z=0;if(a->op){y=a->leaf_p?a->leaf_p[i]:transform(a,x);z=rot(x^y,11);}a->leaves++;return(T){x,x,x,x>=a->threshold,y,z};}
static T join(A*a,T x,T y){uint32_t p=0,q=0;if(a->op){uint32_t c=mix((uint32_t)x.sum^rot((uint32_t)y.sum,7)^x.p^y.q),l=mix(x.p+c+rot(y.q,3)),r=mix(y.p+c+rot(x.q,13));p=l^rot(r,5);q=x.q+y.q+c+l+r;}a->joins++;return(T){x.sum+y.sum,x.min<y.min?x.min:y.min,x.max>y.max?x.max:y.max,x.over+y.over,p,q};}
static int same(T a,T b){return a.sum==b.sum&&a.min==b.min&&a.max==b.max&&a.over==b.over&&a.p==b.p&&a.q==b.q;}
static uint32_t keyhash(const uint32_t*k){return mix(k[0]^rot(k[1],7)^rot(k[2],13)^rot(k[3],21));}
static uint32_t key32(const uint32_t*k){return mix(keyhash(k)^rot(keyhash(k+12),11)^rot(keyhash(k+28),23));}
static void *allocate(A*a,size_t n){if(!n)return NULL;if(n>a->budget-a->bytes){a->denied++;return NULL;}void *p=calloc(1,n);if(!p){a->denied++;return NULL;}a->bytes+=n;if(a->bytes>a->peak_bytes)a->peak_bytes=a->bytes;return p;}
static void release(A*a,void*p,size_t n){if(p){free(p);a->bytes-=n;}}
static void drop_slots(A*a){if(a->slots){a->evictions+=a->resident;release(a,a->slots,(size_t)a->cap*sizeof(Slot));a->slots=NULL;a->resident=0;}memset(a->last,0,(size_t)a->m*4);}
static void drop_memo(A*a){if(a->memo4||a->memo32){release(a,a->memo4,(size_t)a->cap4*sizeof(M4));release(a,a->memo32,(size_t)a->cap32*sizeof(M32));a->memo4=NULL;a->memo32=NULL;a->memo_off++;}}
static void select_memo(A*a){
 if(!a->allow_memo||!a->op)return;
 uint32_t sample[64][4],valid[64]={0},hits=0;
 for(uint32_t k=0;k<64&&k<a->n/4;k++){uint32_t g=(k*UINT32_C(2654435761)+a->epoch*17u)&(a->n/4-1);const uint32_t*p=a->raw+4*g;uint32_t i=keyhash(p)&63;
  if(valid[i]&&!memcmp(sample[i],p,16))hits++;else{memcpy(sample[i],p,16);valid[i]=1;}}
 if(hits>=16&&!a->memo4&&!a->memo32){
  release(a,a->leaf_p,(size_t)a->n*4);a->leaf_p=NULL;
  a->memo4=allocate(a,(size_t)a->cap4*sizeof(M4));
  if(a->cap32)a->memo32=allocate(a,(size_t)a->cap32*sizeof(M32));
  if(a->memo4||a->memo32)a->memo_on++;
 }else if(hits<16)drop_memo(a);
}
static void sync_leaf(A*a){if(!a->op||!a->compact||a->memo4||a->memo32||a->leaf_p)return;
 a->leaf_p=allocate(a,(size_t)a->n*4);if(a->leaf_p)for(uint32_t i=0;i<a->n;i++)a->leaf_p[i]=transform(a,a->raw[i]);
}
static T local(A*a,uint32_t start,uint32_t len){
 if(!a->op){T v={0,UINT32_MAX,0,0,0,0};for(uint32_t i=0;i<len;i++){uint32_t x=a->raw[start+i];v.sum+=x;if(x<v.min)v.min=x;if(x>v.max)v.max=x;v.over+=x>=a->threshold;}a->leaves+=len;return v;}
 if(len==1)return leaf(a,start);
 M4*m4=NULL;M32*m32=NULL;const uint32_t*k=a->raw+start;
 if(len==4&&a->memo4){m4=&a->memo4[keyhash(k)&(a->cap4-1)];a->memo_lookups++;if(m4->valid&&!memcmp(m4->key,k,16)){a->memo_hits++;return m4->v;}}
 if(len==32&&a->memo32){m32=&a->memo32[key32(k)&(a->cap32-1)];a->memo_lookups++;a->look32++;if(m32->valid&&!memcmp(m32->key,k,128)){a->memo_hits++;a->hit32++;return m32->v;}}
 uint32_t h=len/2;T l=local(a,start,h),r=local(a,start+h,h),v=join(a,l,r);
 if(m4){memcpy(m4->key,k,16);m4->valid=1;m4->v=v;}
 if(m32){memcpy(m32->key,k,128);m32->valid=1;m32->v=v;}return v;
}
static T merge4(A*a,T*v){T l=join(a,v[0],v[1]),r=join(a,v[2],v[3]);return join(a,l,r);}
static T macro(A*a,uint32_t j,int global){
 uint32_t mask=a->dirty[j];unsigned count=(unsigned)__builtin_popcount(mask);
 Slot*s=a->slots?&a->slots[j%a->cap]:NULL;int resident=s&&s->owner==j+1;
 if(!resident&&!global&&s&&a->last[j]&&a->epoch-a->last[j]<=4&&count<=2&&(!s->owner||a->epoch-s->last>2)){
  if(s->owner)a->evictions++;else{a->resident++;if(a->resident>a->peak)a->peak=a->resident;}
  s->owner=j+1;s->last=a->epoch;resident=1;a->promotions++;
  for(unsigned i=0;i<4;i++)s->v[i]=local(a,j*a->group+i*(a->group/4),a->group/4);
 }else if(resident){
  if(mask){a->hits++;s->last=a->epoch;}
  if(global)mask=15;
  while(mask){unsigned pos=(unsigned)__builtin_ctz(mask);mask&=mask-1;s->v[pos]=local(a,j*a->group+pos*(a->group/4),a->group/4);}
 }
 if(a->dirty[j])a->last[j]=a->epoch;
 a->dirty[j]=0;return resident?merge4(a,s->v):local(a,j*a->group,a->group);
}
static void full(A*a,int bypass){
 a->rebuilds++;
 if(bypass){for(uint32_t j=0;j<a->m;j++)a->tree[a->m+j]=local(a,j*a->group,a->group);memset(a->dirty,0,a->m);}
 else for(uint32_t j=0;j<a->m;j++)a->tree[a->m+j]=macro(a,j,1);
 for(uint32_t j=a->m-1;j;j--)a->tree[j]=join(a,a->tree[2*j],a->tree[2*j+1]);
 memset(a->bits,0,((size_t)2*a->m+63)/64*8);
}
static void mark(A*a,uint32_t j){a->bits[j>>6]|=UINT64_C(1)<<(j&63);}
static void prop(A*a){
 unsigned phase=a->phase?(a->epoch&3u):0u,rev=a->phase?((a->epoch/4)&1u):0u;
 for(uint32_t lo=a->m;lo;lo>>=1){uint32_t hi=2*lo,first=lo>>6,last=(hi-1)>>6,nw=last-first+1,start=phase*nw/4;int changed=0;
  for(uint32_t t=0;t<nw;t++){uint32_t off=start+t;if(off>=nw)off-=nw;uint32_t wi=first+off;uint64_t mask=UINT64_MAX;
   if(wi==first)mask&=UINT64_MAX<<(lo&63);
   if(wi==last&&(hi&63))mask&=(UINT64_C(1)<<(hi&63))-1;
   uint64_t x=a->bits[wi]&mask;a->bits[wi]&=~mask;
   while(x){unsigned k=rev?63u-(unsigned)__builtin_clzll(x):(unsigned)__builtin_ctzll(x);x^=UINT64_C(1)<<k;uint32_t j=wi*64+k;
    T v=lo==a->m?macro(a,j-lo,0):join(a,a->tree[2*j],a->tree[2*j+1]);
    if(!same(a->tree[j],v)){a->tree[j]=v;if(j>1){mark(a,j/2);changed=1;}}
   }
  }if(!changed)break;
 }
}
void adaptive_free(A*a){if(!a)return;free(a->raw);free(a->tree);free(a->dirty);free(a->last);free(a->slots);free(a->bits);free(a->memo4);free(a->memo32);free(a->leaf_p);free(a);}
A* adaptive_new(uint32_t n,uint32_t cap,uint32_t phase,uint32_t op,uint32_t threshold,uint32_t allow_memo,uint32_t compact,const uint32_t*raw,uint64_t budget,uint32_t escape,uint32_t hier){
 if(!raw||n<128||n>(1u<<24)||(n&(n-1))||cap>n/128||phase>1||op>1||allow_memo>1||compact>1||escape>1||hier>1||budget<sizeof(A))return NULL;
 A*a=calloc(1,sizeof(*a));if(!a)return NULL;a->n=n;a->group=op?32:128;a->shift=op?5:7;a->m=n/a->group;a->cap=cap;a->phase=phase;a->op=op;a->threshold=threshold;a->allow_memo=allow_memo;a->compact=compact;a->escape=escape;a->hier=hier;a->budget=budget;a->bytes=a->peak_bytes=sizeof(*a);
 a->cap4=hier&&n>=256?n/256:n/128;a->cap32=hier&&n>=1024?n/1024:0;
 uint32_t m=a->m;size_t words=((size_t)2*m+63)/64;
 a->raw=allocate(a,(size_t)n*4);a->tree=allocate(a,(size_t)2*m*sizeof(T));a->dirty=allocate(a,m);a->last=allocate(a,(size_t)m*4);a->bits=allocate(a,words*8);
 if(!a->raw||!a->tree||!a->dirty||!a->last||!a->bits){adaptive_free(a);return NULL;}
 memcpy(a->raw,raw,(size_t)n*4);select_memo(a);sync_leaf(a);full(a,1);return a;
}
int adaptive_update(A*a,uint32_t k,const uint32_t*idx,const uint32_t*val){
 if(!a||k>a->n||(k&&(!idx||!val)))return -1;
 for(uint32_t i=0;i<k;i++)if(idx[i]>=a->n)return -2;
 if(a->epoch==UINT32_MAX)return -3;
 a->epoch++;uint32_t count=0,changed=0;
 int direct=a->escape&&(uint64_t)k*5>=(uint64_t)a->n*2;
 for(uint32_t i=0;i<k;i++){uint32_t j=idx[i];if(a->raw[j]==val[i])continue;a->raw[j]=val[i];changed++;
  if(a->leaf_p)a->leaf_p[j]=transform(a,val[i]);
  if(!direct){uint32_t g=j>>a->shift;if(!a->dirty[g]){count++;mark(a,a->m+g);}a->dirty[g]|=(uint8_t)(1u<<((j>>(a->shift-2))&3));}}
 if(!changed)return 0;
 int dense=direct||(a->escape&&count>3*a->m/4);
 if(dense)drop_slots(a);
 if((a->epoch&3u)==0&&k>=a->n/32)select_memo(a);
 sync_leaf(a);
 if(dense){a->escapes++;full(a,1);}
 else{
  if(a->cap&&!a->slots)a->slots=allocate(a,(size_t)a->cap*sizeof(Slot));
  if(count>3*a->m/4)full(a,0);else prop(a);
 }
 return 0;
}
int adaptive_query(const A*a,uint32_t k,const uint32_t*nodes,uint64_t*out){
 if(!a||(k&&(!nodes||!out)))return -1;
 for(uint32_t i=0;i<k;i++)if(!nodes[i]||nodes[i]>=2*(a->n/128))return -2;
 for(uint32_t i=0;i<k;i++){T t=a->tree[nodes[i]];out[6*i]=t.sum;out[6*i+1]=t.min;out[6*i+2]=t.max;out[6*i+3]=t.over;out[6*i+4]=t.p;out[6*i+5]=t.q;}return 0;
}
void adaptive_stats(const A*a,uint64_t*out){out[0]=a->bytes;out[1]=a->leaves;out[2]=a->joins;out[3]=a->rebuilds;out[4]=a->epoch;out[5]=a->promotions;out[6]=a->evictions;out[7]=a->hits;out[8]=a->peak;out[9]=a->cap;out[10]=a->peak_bytes;out[11]=a->memo_lookups;out[12]=a->memo_hits;out[13]=a->memo_on;out[14]=a->memo_off;out[15]=(a->memo4||a->memo32)?1:0;out[16]=a->leaf_transforms;out[17]=a->leaf_p?1:0;out[18]=a->budget;out[19]=a->escapes;out[20]=a->look32;out[21]=a->hit32;out[22]=a->denied;}
