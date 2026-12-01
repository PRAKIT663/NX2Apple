#ifndef HYBRID_AOT_PROBE_H
#define HYBRID_AOT_PROBE_H
#include <stdint.h>
uint32_t aot_eval(uint32_t input);
uint32_t reference_eval(uint32_t input);
uint32_t aot_fallback_rotate(uint32_t value, uint32_t count);
uint32_t aot_v2_eval(uint32_t input);
uint32_t reference_v2_eval(uint32_t input);
uint32_t aot_flags_add(uint32_t a, uint32_t b);
uint32_t aot_flags_sub(uint32_t a, uint32_t b);
uint32_t reference_flags_add(uint32_t a, uint32_t b);
uint32_t reference_flags_sub(uint32_t a, uint32_t b);
double aot_v2_float(double a, double b);
double reference_v2_float(double a, double b);
void aot_v3_simd(const uint32_t *a, const uint32_t *b, uint32_t *out);
void aot_v3_simd_float(const float *a, const float *b, float *out);
uint32_t aot_v3_store(uint32_t *words, uint32_t index, uint32_t value);
uint32_t v3_check_simd(uint32_t seed);
uint32_t v3_check_memory(uint32_t seed);
uint32_t aot_v5_fixture(uint32_t a, uint32_t b);
uint32_t reference_v5_fixture(uint32_t a, uint32_t b);
uint32_t v5_validate(uint64_t *digest);
uint32_t aot_v6_optimized(uint32_t a, uint32_t b);
uint32_t aot_v6_stack(uint32_t a, uint32_t b);
uint32_t reference_v6_stack(uint32_t a, uint32_t b);
void v6_validate(uint32_t *optMatches, uint32_t *stackMatches, uint64_t *optDigest, uint64_t *stackDigest);
void v7_validate(uint32_t *integer, uint32_t *fp, uint32_t *guard, uint32_t *digest);
#endif
