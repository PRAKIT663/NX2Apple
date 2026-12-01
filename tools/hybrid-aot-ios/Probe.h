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
#endif
