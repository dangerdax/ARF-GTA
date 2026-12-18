/* Deterministic content-defined chunk boundaries. Not a cryptographic hash. */
#include <stdint.h>
#include <stddef.h>
static uint64_t mix(uint64_t x) {
    x += UINT64_C(0x9e3779b97f4a7c15);
    x = (x ^ (x >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
    x = (x ^ (x >> 27)) * UINT64_C(0x94d049bb133111eb);
    return x ^ (x >> 31);
}
size_t gear_split(const unsigned char *data, size_t n, size_t min_size,
                  size_t target, size_t max_size, size_t *ends, size_t cap) {
    if (!target || (target & (target-1)) || !min_size || min_size > target || target > max_size) return 0;
    uint64_t table[256], hash = 0;
    for (unsigned i=0;i<256;i++) table[i] = mix(i);
    size_t start = 0, count = 0;
    for (size_t i=0;i<n;i++) {
        hash = (hash << 1) + table[data[i]];
        size_t length = i+1-start;
        if (length >= min_size && ((hash & (target-1)) == 0 || length >= max_size)) {
            if (count >= cap) return 0;
            ends[count++] = i+1; start=i+1; hash=0;
        }
    }
    if (start < n) {if (count>=cap) return 0;ends[count++]=n;}
    return count;
}
