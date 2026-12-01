#include "Probe.h"
#include <stdio.h>
#include <inttypes.h>
#include <math.h>

static int check(uint32_t a, uint32_t b) {
    if (aot_eval(a) != reference_eval(a) || aot_v2_eval(a) != reference_v2_eval(a)) return 0;
    if (aot_flags_add(a,b) != reference_flags_add(a,b) || aot_flags_sub(a,b) != reference_flags_sub(a,b)) return 0;
    double x = (double)(a & 0xffffu) / 8.0 - 4096.0;
    double y = (double)(b & 0x7ffu) / 16.0 - 64.0;
    return aot_v2_float(x,y) == reference_v2_float(x,y) && v3_check_simd(a) && v3_check_memory(b);
}
int main(void) {
    uint32_t values[] = {0, 1, 0xffffffffu, 0x80000000u, 0x7fffffffu, 15, 16};
    unsigned count = 0;
    for (unsigned i = 0; i < sizeof values / sizeof values[0]; i++)
        for (unsigned j = 0; j < sizeof values / sizeof values[0]; j++) {
            if (!check(values[i], values[j])) return 1;
            ++count;
        }
    uint32_t state = 42;
    for (unsigned i = 0; i < 10000; i++) {
        state = state * 1664525u + 1013904223u;
        uint32_t other = state * 22695477u + 1u;
        if (!check(state, other)) {
            fprintf(stderr, "Mismatch input=%" PRIu32 "\n", state);
            return 1;
        }
        ++count;
    }
    printf("Native ARM64 V3: %u inputs matched across V1/V2, flags, floating point, SIMD and guarded memory\n", count);
    return 0;
}
