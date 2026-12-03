#include "texture_policy.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    dm_sampler_state s={16,0,1,1,1,0}, a;
    a=dm_balanced_sampler(s,1); assert(a.anisotropy==4 && a.lod_bias==0.25f);
    a=dm_balanced_sampler(s,2); assert(a.anisotropy==2 && a.lod_bias==0.5f);
    a=dm_balanced_sampler(s,0); assert(a.anisotropy==16 && a.lod_bias==0);
    s.comparison_or_reduction=1; a=dm_balanced_sampler(s,2); assert(a.anisotropy==16 && a.lod_bias==0);
    s.comparison_or_reduction=0; s.repeat_addressing=0; a=dm_balanced_sampler(s,2); assert(a.anisotropy==16);
    s.repeat_addressing=1; s.mipmapped=0; a=dm_balanced_sampler(s,1); assert(a.anisotropy==16);
    s.mipmapped=1; s.ordinary_color=0; a=dm_balanced_sampler(s,2); assert(a.anisotropy==16);
    s.ordinary_color=1; s.lod_bias=-0.25f; a=dm_balanced_sampler(s,2); assert(a.anisotropy==16 && a.lod_bias==-0.25f);
    s.lod_bias=0; s.anisotropy=1; a=dm_balanced_sampler(s,2); assert(a.anisotropy==1);
    puts("PASS: 9 sampler-policy tests, including non-color, comparison, non-mip, clamped, and explicit LOD settings");
}
