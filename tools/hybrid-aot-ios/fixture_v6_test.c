#include "Probe.h"
#include <stdio.h>
#include <inttypes.h>
int main(void) {
    uint32_t opt, stack;
    uint64_t optDigest, stackDigest;
    v6_validate(&opt, &stack, &optDigest, &stackDigest);
    printf("V6 optimized %u/10049 digest %016" PRIx64 ", stack/call %u/10049 digest %016" PRIx64 "\n",
           opt, optDigest, stack, stackDigest);
    return opt != 10049 || stack != 10049 || optDigest != UINT64_C(0x36b5a91180562492) || stackDigest != UINT64_C(0x824baa8dea35e1fc);
}
