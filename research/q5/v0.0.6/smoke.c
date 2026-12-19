#include <stdint.h>
#include <stdlib.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef struct A A;typedef struct D D;
A* adaptive_new(uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,const uint32_t*,uint64_t,uint32_t,uint32_t);
void adaptive_free(A*);int adaptive_update(A*,uint32_t,const uint32_t*,const uint32_t*);int adaptive_query(const A*,uint32_t,const uint32_t*,uint64_t*);void adaptive_stats(const A*,uint64_t*);
D* diamond_new(uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,const uint32_t*);
void diamond_free(D*);int diamond_update(D*,uint32_t,const uint32_t*,const uint32_t*);int diamond_query(const D*,uint32_t,const uint32_t*,uint64_t*);
static uint32_t rng=1907;
static uint32_t rnd(void){rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return rng;}
int main(void){
 enum{N=8192,K=127};
 static uint32_t raw[N],idx[N],val[N],nodes[K];static uint64_t ref[K*6],out[K*6],st[23];
 unsigned matches=0;
 for(unsigned j=0;j<K;j++)nodes[j]=j+1;
 for(unsigned op=0;op<2;op++)for(unsigned tight=0;tight<2;tight++)for(unsigned escape=0;escape<2;escape++){
  for(unsigned j=0;j<N;j++)raw[j]=j%32+1;
  uint64_t budget=tight?N*11/2+4096:N*9+4096;
  assert(!adaptive_new(N,N/512,1,op,100,1,1,raw,N,escape,1));
  A*a=adaptive_new(N,N/512,1,op,100,1,1,raw,budget,escape,1);
  D*b=diamond_new(N,128,0,op,100,0,raw);assert(a&&b);
  for(unsigned e=0;e<49;e++){
   unsigned k=e<12?N:e%7==0?0:e%7==1?N:e%7==2?N/2:17;
   for(unsigned j=0;j<k;j++){idx[j]=e<12?j:rnd()&(N-1);val[j]=e<4||(e>=8&&e<12)?j%32+e:rnd();}
   assert(!adaptive_update(a,k,idx,val));assert(!diamond_update(b,k,idx,val));
   assert(!adaptive_query(a,K,nodes,out));assert(!diamond_query(b,K,nodes,ref));assert(!memcmp(out,ref,sizeof(ref)));matches++;
   adaptive_stats(a,st);assert(st[0]<=budget&&st[10]<=budget&&st[21]<=st[20]);if(!escape)assert(!st[19]);
  }
  adaptive_stats(a,st);if(op){assert(st[12]>0&&st[13]>0&&st[14]>0&&st[21]>0);}else assert(!st[13]);
  if(escape)assert(st[19]>0);
  idx[0]=0;idx[1]=N;assert(adaptive_update(a,2,idx,val)==-2);
  assert(!adaptive_query(a,K,nodes,out));assert(!memcmp(out,ref,sizeof(ref)));
  uint32_t invalid=K+1;assert(adaptive_query(a,1,&invalid,out)==-2);
  adaptive_free(a);diamond_free(b);
 }
 printf("%u exact cross-engine snapshots; all eight mode/budget combinations, dense transitions, full-key hierarchical memo, invalid batch atomicity, hard cap rejection, duplicate random writes exercised\n",matches);
 return 0;
}
