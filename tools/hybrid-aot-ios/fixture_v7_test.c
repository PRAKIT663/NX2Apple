#include "Probe.h"
#include <stdio.h>
#include <inttypes.h>

int main(void) {
    uint32_t integer, fp, guard, digest;
    v7_validate(&integer, &fp, &guard, &digest);
    printf("V7 SSE2 integer %u/10049, FP64 %u/10049, guards %u/10049, digest %08" PRIx32 "\n",
           integer, fp, guard, digest);
    return integer != 10049 || fp != 10049 || guard != 10049 || digest != 0x03b898b6u;
}
