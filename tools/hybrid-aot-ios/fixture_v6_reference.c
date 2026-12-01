#include "Probe.h"

#ifdef X86_NATIVE
extern uint32_t fixture_x86(uint32_t a, uint32_t b);
extern uint32_t fixture_stack_x86(uint32_t a, uint32_t b);
#define OPT fixture_x86
#define STACK fixture_stack_x86
#else
#define OPT aot_v6_optimized
#define STACK aot_v6_stack
#endif

uint32_t reference_v6_stack(uint32_t a, uint32_t b) {
    const uint32_t mixed = (a ^ b) * 9u + b;
    const uint32_t rotated = (mixed << 7) | (mixed >> 25);
    return (rotated + a) ^ b;
}

static void check(uint32_t a, uint32_t b, uint32_t *optMatches, uint32_t *stackMatches,
                  uint64_t *optDigest, uint64_t *stackDigest) {
    uint32_t opt = OPT(a,b), stack = STACK(a,b);
    if (opt == reference_v5_fixture(a,b)) ++*optMatches;
    if (stack == reference_v6_stack(a,b)) ++*stackMatches;
    *optDigest = (*optDigest ^ opt) * UINT64_C(1099511628211);
    *stackDigest = (*stackDigest ^ stack) * UINT64_C(1099511628211);
}

void v6_validate(uint32_t *optMatches, uint32_t *stackMatches, uint64_t *optDigest, uint64_t *stackDigest) {
    const uint32_t edges[] = {0, 1, 7, 8, 0xffffffffu, 0x80000000u, 0x7fffffffu};
    uint32_t state = 42u;
    *optMatches = *stackMatches = 0;
    *optDigest = *stackDigest = UINT64_C(14695981039346656037);
    for (unsigned i = 0; i < 7; ++i)
        for (unsigned j = 0; j < 7; ++j)
            check(edges[i], edges[j], optMatches, stackMatches, optDigest, stackDigest);
    for (unsigned i = 0; i < 10000; ++i) {
        state = state * 1664525u + 1013904223u;
        check(state, state * 22695477u + 1u, optMatches, stackMatches, optDigest, stackDigest);
    }
}
