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

uint32_t reference_v2_eval(uint32_t input) {
    uint32_t state = input, count = (input & 7u) + 1u;
    uint32_t scratch[8] = {0};
    for (uint32_t i = 0; i < count; ++i) {
        scratch[i] = state;
        uint64_t sum = (uint64_t)state + 0x7fffffffu;
        state = (uint32_t)sum;
        if (sum >> 32) state ^= 1u;
        else state += i;
        if (state & 1u) state ^= scratch[i];
        else state = (state << 3u) | (state >> 29u);
    }
    return state ^ scratch[count - 1u];
}

static uint32_t common_flags(uint32_t a, uint32_t b, uint32_t r) {
    unsigned ones = 0;
    for (unsigned i = 0; i < 8; ++i) ones += (r >> i) & 1u;
    return ((r == 0) ? 2u : 0u) | ((r >> 31) ? 4u : 0u) |
           (((a ^ b ^ r) & 16u) ? 16u : 0u) | ((ones % 2 == 0) ? 32u : 0u);
}
uint32_t reference_flags_add(uint32_t a, uint32_t b) {
    uint32_t r = a + b;
    return common_flags(a, b, r) | (((uint64_t)a + b > 0xffffffffu) ? 1u : 0u)
        | ((~(a ^ b) & (a ^ r) & 0x80000000u) ? 8u : 0u);
}
uint32_t reference_flags_sub(uint32_t a, uint32_t b) {
    uint32_t r = a - b;
    return common_flags(a, b, r) | (a < b ? 1u : 0u)
        | (((a ^ b) & (a ^ r) & 0x80000000u) ? 8u : 0u);
}
double reference_v2_float(double a, double b) {
    volatile double product = a * b;
    return product + b;
}

/* Independent scalar reference for the fixed SIMD fixtures. */
uint32_t v3_check_simd(uint32_t seed) {
    uint32_t a[4], b[4], expected[4], actual[4];
    float fa[4], fb[4], fout[4];
    for (unsigned i = 0; i < 4; ++i) {
        seed = seed * 1664525u + 1013904223u;
        a[i] = seed;
        b[i] = seed * 22695477u + 1u;
        fa[i] = (float)(a[i] & 65535u) / 8.0f - 4096.0f;
        fb[i] = (float)(b[i] & 2047u) / 16.0f - 64.0f;
        expected[i] = (a[i] + b[i]) * b[i];
    }
    aot_v3_simd(a, b, actual);
    aot_v3_simd_float(fa, fb, fout);
    for (unsigned i = 0; i < 4; ++i) {
        volatile float product = fa[i] * fb[i];
        if (actual[i] != (expected[(i + 1u) & 3u] ^ a[i])
            || fout[i] != product + fb[i]) return 0;
    }
    return 1;
}

uint32_t v3_check_memory(uint32_t seed) {
    uint32_t storage[66];
    for (unsigned i = 0; i < 66; ++i) storage[i] = seed ^ i;
    uint32_t index = seed & 63u, value = seed + 0x12345678u;
    if (aot_v3_store(storage + 1, index, value) != 1) return 0;
    if (aot_v3_store(storage + 1, 64u, value) != 0) return 0;
    if (aot_v3_store(storage + 1, 0xffffffffu, value) != 0) return 0;
    for (unsigned i = 0; i < 66; ++i)
        if (storage[i] != (i == index + 1u ? value : (seed ^ i))) return 0;
    return 1;
}
