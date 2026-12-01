#include "Probe.h"

/* The deliberately interpreted, precompiled operation. No runtime code generation. */
uint32_t aot_fallback_rotate(uint32_t value, uint32_t count) {
    count &= 31u;
    return (value << count) | (value >> ((32u - count) & 31u));
}

/* Independent native C expression for the original synthetic calculation. */
uint32_t reference_eval(uint32_t input) {
    const uint32_t a = input + 5u;
    const uint32_t b = (a ^ 0x13579bdfu) * 3u + 17u;
    const uint32_t sum = a + b;
    return ((sum << 7u) | (sum >> 25u)) ^ 0xa55aa55au;
}
