#pragma once
#include <math.h>
#include <stdbool.h>
#include <stdint.h>

enum dm_camera_area { DM_CAMERA_OFF=0, DM_CAMERA_RIGHT=1, DM_CAMERA_HALF=2, DM_CAMERA_FREE=3 };
static inline bool dm_camera_accept(int area, double x, double y) {
    if (!isfinite(x)||!isfinite(y)||x<0||x>1||y<0||y>1||area==DM_CAMERA_OFF) return false;
    if (area==DM_CAMERA_FREE) return true;
    if (area==DM_CAMERA_HALF) return x>=0.5;
    return x>=2.0/3.0;
}
static inline void dm_camera_axes(int32_t *x, int32_t *y, double gain, bool flipX, bool flipY, bool enabled) {
    if (!enabled) {*x=0;*y=0;return;}
    if (!isfinite(gain)) gain=1;
    gain=fmin(2.0,fmax(0.5,gain));
    double a=(*x)*(flipX ? -gain : gain), b=(*y)*(flipY ? -gain : gain);
    double magnitude=hypot(a,b);
    if (magnitude>32767) {a*=32767/magnitude;b*=32767/magnitude;}
    *x=(int32_t)lround(a);*y=(int32_t)lround(b);
}
