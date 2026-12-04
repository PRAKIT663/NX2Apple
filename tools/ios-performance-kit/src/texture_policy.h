#ifndef DM_TEXTURE_POLICY_H
#define DM_TEXTURE_POLICY_H
/* Conservative sampler-only policy for an original renderer. It deliberately
 * leaves texture storage, compressed block format, color space, alpha and mip
 * allocations untouched. It does NOT claim to save texture memory. */
#include <math.h>
typedef struct {
    unsigned anisotropy;
    float lod_bias;
    unsigned ordinary_color, repeat_addressing, mipmapped, comparison_or_reduction;
} dm_sampler_state;
static inline dm_sampler_state dm_balanced_sampler(dm_sampler_state s, unsigned quality) {
    if (quality > 2 || !quality || !s.ordinary_color || !s.repeat_addressing ||
        !s.mipmapped || s.comparison_or_reduction || !isfinite(s.lod_bias) ||
        fabsf(s.lod_bias)>0.00001f) return s;
    const unsigned ceiling=quality==1 ? 4 : 2;
    if (s.anisotropy>ceiling) s.anisotropy=ceiling;
    s.lod_bias=quality==1 ? 0.25f : 0.5f;
    return s;
}
#endif
