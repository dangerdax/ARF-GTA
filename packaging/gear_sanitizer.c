/* Deterministic native boundary fuzz; compile alongside shipped gear.c. */
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
size_t gear_split(const unsigned char*,size_t,size_t,size_t,size_t,size_t*,size_t);
static uint64_t state=UINT64_C(0xa4e9f00d31922ef1);
static uint32_t rng(void) {state^=state<<13;state^=state>>7;state^=state<<17;return (uint32_t)state;}
int main(void) {
    const size_t max=262144;
    unsigned char *data=malloc(max);size_t *ends=malloc((max+2)*sizeof(*ends));
    assert(data&&ends);
    for (unsigned i=0;i<10000;i++){
        size_t n=rng()%(max+1),target=(size_t)1<<(4+rng()%12),min=target/4,cap=n/min+2;
        for(size_t j=0;j<n;j++)data[j]=(i%11==0)?0:(unsigned char)rng();
        size_t k=gear_split(data,n,min,target,target*4,ends,cap);
        assert((n==0 && k==0)||(n>0 && k>0 && k<=cap && ends[k-1]==n));
        size_t prev=0;
        for(size_t j=0;j<k;j++){assert(ends[j]>prev && ends[j]-prev<=target*4 && (j+1==k || ends[j]-prev>=min));prev=ends[j];}
        assert(gear_split(data,n,min,target+1,target*4,ends,cap)==0);
        if(n>0)assert(gear_split(data,n,min,target,target*4,ends,0)==0);
    }
    free(data);free(ends);puts("PASS: 10,000 deterministic gear_split cases + invalid target and zero capacity; ASan/UBSan build.");return 0;
}
