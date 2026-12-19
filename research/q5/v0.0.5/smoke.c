#include <stdint.h>
#include <stdlib.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef struct A A;
A* adaptive_new(uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,const uint32_t*);
void adaptive_free(A*);
int adaptive_update(A*,uint32_t,const uint32_t*,const uint32_t*);
int adaptive_query(const A*,uint32_t,const uint32_t*,uint64_t*);
void adaptive_stats(const A*,uint64_t*);
int main(void){
 enum{N=4096};static uint32_t raw[N],idx[N],val[N],nodes[31];static uint64_t ref[186],out[186],st[18];
 unsigned matches=0;
 for(unsigned op=0;op<2;op++){
  for(unsigned j=0;j<N;j++)raw[j]=j%4+1;
  for(unsigned j=0;j<31;j++)nodes[j]=j+1;
  A*a=adaptive_new(N,32,1,op,100,1,1,raw),*b=adaptive_new(N,0,0,op,100,0,0,raw);assert(a&&b);
  for(unsigned e=0;e<17;e++){
   unsigned k=e%5==0?0:N;
   for(unsigned j=0;j<k;j++){idx[j]=j;val[j]=e<8?(j*2654435761u+e):(j%4+e);}
   assert(adaptive_update(a,k,idx,val)==0);assert(adaptive_update(b,k,idx,val)==0);
   assert(adaptive_query(a,31,nodes,out)==0);assert(adaptive_query(b,31,nodes,ref)==0);assert(!memcmp(out,ref,sizeof(ref)));matches++;
  }
  adaptive_stats(a,st);if(op)assert(st[12]>0&&st[13]>0&&st[14]>0);else assert(st[13]==0);
  idx[0]=N;assert(adaptive_update(a,1,idx,val)==-2);adaptive_free(a);adaptive_free(b);
 }
 printf("%u exact cross-engine matches, 2 rejected invalid updates, memo activation/deactivation exercised\n",matches);return 0;
}
