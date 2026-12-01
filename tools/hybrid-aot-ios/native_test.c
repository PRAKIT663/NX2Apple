#include "Probe.h"
#include <stdio.h>
#include <inttypes.h>

int main(void) {
    uint32_t values[] = {0, 1, 0xffffffffu, 0x80000000u, 0x7fffffffu};
    for (unsigned i = 0; i < sizeof values / sizeof values[0]; i++)
        if (aot_eval(values[i]) != reference_eval(values[i])) return 1;
    uint32_t state = 42;
    for (unsigned i = 0; i < 10000; i++) {
        state = state * 1664525u + 1013904223u;
        uint32_t a = aot_eval(state), r = reference_eval(state);
        if (a != r) {
            fprintf(stderr, "Mismatch input=%" PRIu32 "\n", state);
            return 1;
        }
    }
    puts("Native ARM64: 10,005 synthetic inputs matched");
    return 0;
}
