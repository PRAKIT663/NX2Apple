#include "Probe.h"
#include <stdio.h>
#include <inttypes.h>

int main(void) {
    uint64_t digest;
    uint32_t count = v5_validate(&digest);
    printf("V5 fixture %u/10049 cases, digest %016" PRIx64 "\n", count, digest);
    return count != 10049 || digest != UINT64_C(0x36b5a91180562492);
}
