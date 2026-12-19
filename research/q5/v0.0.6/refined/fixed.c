#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>

typedef struct {uint64_t sum;uint32_t min,max,over,p,q;} T;
typedef struct {
  uint32_t n,b,m,mode,epoch,op,threshold; uint32_t *raw,*queue,*leaf_p; uint8_t *mark;
  T *tree; uint64_t *bits;
  uint64_t bytes,leaves,joins,rebuilds,leaf_transforms;
} D;

static uint32_t rot(uint32_t x,unsigned k){return (x<<k)|(x>>(32u-k));}
static uint32_t mix(uint32_t x){x^=x>>16;x*=UINT32_C(0x7feb352d);x^=x>>15;x*=UINT32_C(0x846ca68b);return x^(x>>16);}
static uint32_t transform(D*a,uint32_t x){uint32_t y=x;for(unsigned i=0;i<8;i++)y=mix(y+UINT32_C(0x9e3779b9)+i);a->leaf_transforms++;return y;}
static T leaf(D*a,uint32_t i){uint32_t x=a->raw[i],y=0,z=0;if(a->op){y=a->leaf_p?a->leaf_p[i]:transform(a,x);z=rot(x^y,11);}a->leaves++;return(T){x,x,x,x>=a->threshold,y,z};}
static T join(D*a,T x,T y){uint32_t p=0,q=0;if(a->op){uint32_t c=mix((uint32_t)x.sum^rot((uint32_t)y.sum,7)^x.p^y.q),l=mix(x.p+c+rot(y.q,3)),r=mix(y.p+c+rot(x.q,13));p=l^rot(r,5);q=x.q+y.q+c+l+r;}a->joins++;return(T){x.sum+y.sum,x.min<y.min?x.min:y.min,x.max>y.max?x.max:y.max,x.over+y.over,p,q};}
static int same(T a,T b){return a.sum==b.sum&&a.min==b.min&&a.max==b.max&&a.over==b.over&&a.p==b.p&&a.q==b.q;}
static T local(D*d,uint32_t start,uint32_t len){
  if(!d->op){T v={0,UINT32_MAX,0,0,0,0};for(uint32_t i=0;i<len;i++){uint32_t x=d->raw[start+i];v.sum+=x;if(x<v.min)v.min=x;if(x>v.max)v.max=x;v.over+=x>=d->threshold;}d->leaves+=len;return v;}
  if(len==1)return leaf(d,start);
  uint32_t h=len/2;
  T a=local(d,start,h),b=local(d,start+h,h);
  return join(d,a,b);
}
static T block(D*d,uint32_t j){return local(d,j*d->b,d->b);}
static void rebuild(D*d){
  d->rebuilds++;
  for(uint32_t j=0;j<d->m;j++)d->tree[d->m+j]=block(d,j);
  for(uint32_t j=d->m-1;j;j--)d->tree[j]=join(d,d->tree[j*2],d->tree[j*2+1]);
}
static unsigned cmp32(const void*a,const void*b){uint32_t x=*(const uint32_t*)a,y=*(const uint32_t*)b;return x>y?1:x<y?(unsigned)-1:0;}
static int cmp(const void*a,const void*b){unsigned z=cmp32(a,b);return z==0?0:z==1?1:-1;}
void diamond_free(D*d){if(!d)return;free(d->raw);free(d->tree);free(d->queue);free(d->mark);free(d->bits);free(d->leaf_p);free(d);}
D* diamond_new(uint32_t n,uint32_t b,uint32_t mode,uint32_t op,uint32_t threshold,uint32_t compact,const uint32_t* raw){
  if(!raw||n<128||n>(1u<<24)||(n&(n-1))||!b||b>128||(b&(b-1))||mode>3||op>1||compact>1)return NULL;
  D*d=calloc(1,sizeof(*d));if(!d)return NULL;
  d->n=n;d->b=b;d->m=n/b;d->mode=mode;d->op=op;d->threshold=threshold;uint32_t m=d->m;
  d->bytes=sizeof(*d)+(uint64_t)n*sizeof(uint32_t)+(uint64_t)2*m*sizeof(T);
  d->raw=malloc((size_t)n*sizeof(uint32_t));d->tree=calloc((size_t)2*m,sizeof(T));
  if(mode==1){d->queue=malloc((size_t)m*sizeof(uint32_t));d->mark=calloc(m,1);d->bytes+=(uint64_t)m*5;}
  if(mode>=2){size_t words=((size_t)2*m+63)/64;d->bits=calloc(words,sizeof(uint64_t));d->bytes+=words*sizeof(uint64_t);}
  if(!d->raw||!d->tree||(mode==1&&(!d->queue||!d->mark))||(mode>=2&&!d->bits)){diamond_free(d);return NULL;}
  memcpy(d->raw,raw,(size_t)n*sizeof(uint32_t));if(op&&compact){d->leaf_p=malloc((size_t)n*4);if(!d->leaf_p){diamond_free(d);return NULL;}d->bytes+=(uint64_t)n*4;for(uint32_t i=0;i<n;i++)d->leaf_p[i]=transform(d,d->raw[i]);}rebuild(d);return d;
}
static int setbit(D*d,uint32_t j){uint64_t mask=UINT64_C(1)<<(j&63),*p=&d->bits[j>>6];int was=!!(*p&mask);*p|=mask;return !was;}
static void list_update(D*d,uint32_t count){
  qsort(d->queue,count,sizeof(uint32_t),cmp);
  uint32_t m=d->m,out=0;
  for(uint32_t i=0;i<count;i++){uint32_t j=d->queue[i];d->mark[j]=0;T v=block(d,j);uint32_t k=m+j;if(!same(d->tree[k],v)){d->tree[k]=v;uint32_t p=k/2;if(p&&(!out||d->queue[out-1]!=p))d->queue[out++]=p;}}
  while(out){count=out;out=0;for(uint32_t i=0;i<count;i++){uint32_t j=d->queue[i];T v=join(d,d->tree[2*j],d->tree[2*j+1]);if(!same(d->tree[j],v)){d->tree[j]=v;uint32_t p=j/2;if(p&&(!out||d->queue[out-1]!=p))d->queue[out++]=p;}}}
}
static void bitmap_update(D*d){
  uint32_t m=d->m; unsigned reverse=d->mode==2?((d->epoch/4)&1u):0u, phase=d->mode==2?(d->epoch&3u):0u;
  /* A tree level occupies [lo,2*lo). At small levels multiple levels share one word. */
  for(uint32_t lo=m;lo;lo>>=1){
    uint32_t hi=2*lo,first=lo>>6,last=(hi-1)>>6,nw=last-first+1,start=(phase*nw)/4;
    unsigned changed=0;
    for(uint32_t t=0;t<nw;t++){
      uint32_t off=start+t;if(off>=nw)off-=nw;
      uint32_t wi=first+off;uint64_t mask=UINT64_MAX;
      if(wi==first)mask&=UINT64_MAX<<(lo&63);
      if(wi==last&&(hi&63))mask&=(UINT64_C(1)<<(hi&63))-1;
      uint64_t x=d->bits[wi]&mask;d->bits[wi]&=~mask;
      while(x){
        unsigned k=reverse?63u-(unsigned)__builtin_clzll(x):(unsigned)__builtin_ctzll(x);
        x^=UINT64_C(1)<<k;uint32_t j=wi*64+k;
        T v=lo==m?block(d,j-m):join(d,d->tree[j*2],d->tree[j*2+1]);
        if(!same(d->tree[j],v)){d->tree[j]=v;if(j>1){setbit(d,j/2);changed=1;}}
      }
    }
    if(!changed)break;
  }
}
int diamond_update(D*d,uint32_t k,const uint32_t*idx,const uint32_t*val){
  if(!d||k>d->n||(k&&(!idx||!val)))return -1;
  /* Validate before touching state. Duplicates are allowed, final write wins. */
  for(uint32_t i=0;i<k;i++)if(idx[i]>=d->n)return -2;
  d->epoch++;uint32_t count=0;
  for(uint32_t i=0;i<k;i++){
    uint32_t j=idx[i];if(d->raw[j]==val[i])continue;
    d->raw[j]=val[i];if(d->leaf_p)d->leaf_p[j]=transform(d,val[i]);uint32_t g=j/d->b;
    if(d->mode==0){count=1;}
    else if(d->mode==1){if(!d->mark[g]){d->mark[g]=1;d->queue[count++]=g;}}
    else {count+=(uint32_t)setbit(d,d->m+g);}
  }
  if(!count)return 0;
  if(d->mode==0||count>d->m/3){
    if(d->mode==1)memset(d->mark,0,d->m);
    if(d->mode>=2)memset(d->bits,0,((size_t)2*d->m+63)/64*sizeof(uint64_t));
    rebuild(d);return 0;
  }
  if(d->mode==1)list_update(d,count);else bitmap_update(d);
  return 0;
}
int diamond_query(const D*d,uint32_t k,const uint32_t*nodes,uint64_t*out){
  if(!d||(k&&(!nodes||!out)))return -1;
  for(uint32_t i=0;i<k;i++)if(!nodes[i]||nodes[i]>=2*d->m)return -2;
  for(uint32_t i=0;i<k;i++){T t=d->tree[nodes[i]];out[6*i]=t.sum;out[6*i+1]=t.min;out[6*i+2]=t.max;out[6*i+3]=t.over;out[6*i+4]=t.p;out[6*i+5]=t.q;}return 0;
}
void diamond_stats(const D*d,uint64_t*out){out[0]=d->bytes;out[1]=d->leaves;out[2]=d->joins;out[3]=d->rebuilds;out[4]=d->epoch;out[16]=d->leaf_transforms;out[17]=d->leaf_p?1:0;}
