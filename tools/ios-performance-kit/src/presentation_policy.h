#ifndef DM_PRESENTATION_POLICY_H
#define DM_PRESENTATION_POLICY_H
/* Generic surface sizing, independent of application assets or GPU texture formats.
 * This adjusts the presentation drawable only. It does not change internal
 * 3D targets, game simulation timing, or the supported device list. */
#include <math.h>
#include <stdint.h>
#include <string.h>
typedef struct {
    double scale;
    unsigned width, height, effective_cap;
} dm_presentation_plan;
static inline unsigned dm_presentation_cap(const char *choice, uint64_t memory,
                                            int thermal, int low_power) {
    if (choice) {
        if (!strcmp(choice,"0")) return 0;
        if (!strcmp(choice,"480")) return 480;
        if (!strcmp(choice,"540")) return 540;
        if (!strcmp(choice,"720")) return 720;
        if (!strcmp(choice,"860")) return 860;
        if (!strcmp(choice,"1080")) return 1080;
    }
    /* Missing or unknown input is conservative. Auto selects based on available
     * device class, not an untested model's marketing name. */
    if (!choice || strcmp(choice,"auto")) return 540;
    if (thermal >= 3) return 480;
    if (thermal >= 2 || low_power) return 540;
    return memory > (UINT64_C(5) << 30) ? 720 : 540;
}
static inline dm_presentation_plan dm_plan_presentation(
    double width, double height, double native_scale, double max_width,
    const char *choice, uint64_t memory, int thermal, int low_power) {
    dm_presentation_plan p={0,0,0,0};
    if (!isfinite(width) || !isfinite(height) || !isfinite(native_scale) ||
        width <= 0 || height <= 0 || native_scale <= 0) return p;
    unsigned cap=dm_presentation_cap(choice,memory,thermal,low_power);
    double scale=native_scale;
    if (isfinite(max_width) && max_width>0) scale=fmin(scale,max_width/width);
    if (cap) scale=fmin(scale,(double)cap/fmin(width,height));
    double w=width*scale,h=height*scale;
    if (!isfinite(w) || !isfinite(h) || w<1 || h<1 || w>32768 || h>32768) return p;
    p.scale=scale;
    p.width=(unsigned)floor(w+1e-7);
    p.height=(unsigned)floor(h+1e-7);
    p.effective_cap=cap;
    return p;
}
#endif
