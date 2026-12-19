#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <sys/resource.h>
typedef struct A A;typedef struct D D;
A* adaptive_new(uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,const uint32_t*);
void adaptive_free(A*);int adaptive_update(A*,uint32_t,const uint32_t*,const uint32_t*);int adaptive_query(const A*,uint32_t,const uint32_t*,uint64_t*);void adaptive_stats(const A*,uint64_t*);
D* diamond_new(uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,const uint32_t*);
void diamond_free(D*);int diamond_update(D*,uint32_t,const uint32_t*,const uint32_t*);int diamond_query(const D*,uint32_t,const uint32_t*,uint64_t*);void diamond_stats(const D*,uint64_t*);
static uint32_t rng=437;static uint32_t next(void){rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return rng;}
int main(int argc,char**argv){
 if(argc!=2)return 2;
 int full=!strcmp(argv[1],"full"),dense=!strcmp(argv[1],"dense"),flat=!strcmp(argv[1],"flat"),q5=!strcmp(argv[1],"q5");if(!full&&!dense&&!flat&&!q5)return 2;
 const uint32_t n=1u<<20,k=n/50;uint32_t *raw=malloc((size_t)n*4),*idx=malloc((size_t)k*4),*val=malloc((size_t)k*4),nodes[32];uint64_t out[192],stats[18]={0};assert(raw&&idx&&val);
 for(uint32_t i=0;i<n;i++)raw[i]=next();
 for(uint32_t j=0;j<32;j++)nodes[j]=j+1;
 A*a=NULL;D*d=NULL;
 if(full||dense)d=diamond_new(n,full?1:128,full?3:0,1,1u<<31,dense?1:0,raw);else a=adaptive_new(n,n/128,q5?1:0,1,1u<<31,1,1,raw);
 assert(a||d);
 for(uint32_t e=0;e<13;e++){
  if(e){for(uint32_t i=0;i<k;i++){idx[i]=next()&(n-1);val[i]=next();}
   assert(a?adaptive_update(a,k,idx,val)==0:diamond_update(d,k,idx,val)==0);}
  assert(a?adaptive_query(a,32,nodes,out)==0:diamond_query(d,32,nodes,out)==0);
  for(unsigned j=0;j<192;j++)printf("%llu\n",(unsigned long long)out[j]);
 }
 if(a){adaptive_stats(a,stats);adaptive_free(a);}else{diamond_stats(d,stats);stats[10]=stats[0];diamond_free(d);}
 free(raw);free(idx);free(val);struct rusage r;assert(getrusage(RUSAGE_SELF,&r)==0);
 fprintf(stderr,"{\"rss_kib\":%ld,\"peak_native_heap_bytes\":%llu,\"leaf_transforms\":%llu}\n",r.ru_maxrss,(unsigned long long)stats[10],(unsigned long long)stats[16]);return 0;
}
