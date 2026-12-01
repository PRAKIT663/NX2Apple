#include "Probe.h"

#ifdef X86_NATIVE
extern uint32_t fixture_x86(uint32_t a, uint32_t b);
#define FIXTURE fixture_x86
#else
#define FIXTURE aot_v5_fixture
#endif

/* Independent C oracle, defined wrapping arithmetic. */
uint32_t reference_v5_fixture(uint32_t a, uint32_t b) {
    uint32_t count = (b & 7u) + 1u;
    while (count) {
        a = a * 13u + b;
        a = (a << 5) | (a >> 27);
        if (a & 1u) a ^= b;
        else a += count;
        b += 3u;
        --count;
    }
    return a;
}

static void check(uint32_t a, uint32_t b, uint32_t *matches, uint64_t *digest) {
    uint32_t result = FIXTURE(a, b);
    if (result == reference_v5_fixture(a, b)) ++*matches;
    *digest = (*digest ^ result) * UINT64_C(1099511628211);
}

uint32_t v5_validate(uint64_t *digest) {
    const uint32_t edges[] = {0, 1, 7, 8, 0xffffffffu, 0x80000000u, 0x7fffffffu};
    uint32_t matches = 0, state = 42u;
    *digest = UINT64_C(14695981039346656037);
    for (unsigned i = 0; i < 7; ++i)
        for (unsigned j = 0; j < 7; ++j)
            check(edges[i], edges[j], &matches, digest);
    for (unsigned i = 0; i < 10000; ++i) {
        state = state * 1664525u + 1013904223u;
        check(state, state * 22695477u + 1u, &matches, digest);
    }
    return matches;
}
