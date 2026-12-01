#ifndef HYBRID_AOT_PROBE_H
#define HYBRID_AOT_PROBE_H
#include <stdint.h>
uint32_t aot_eval(uint32_t input);
uint32_t reference_eval(uint32_t input);
uint32_t aot_fallback_rotate(uint32_t value, uint32_t count);
#endif
