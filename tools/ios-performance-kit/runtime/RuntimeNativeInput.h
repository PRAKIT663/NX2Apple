#ifndef EMBER_RUNTIME_NATIVE_INPUT_H
#define EMBER_RUNTIME_NATIVE_INPUT_H

// Use the existing generic host's published input boundary, not fixed offsets
// into an executable. This is a frontend mapping with no data or auth access.
#include <stdbool.h>
#include <math.h>
#include <string.h>
#include "dm_input.h"

typedef struct {
    uint64_t buttons;
    int32_t lx, ly, rx, ry;
} EmberNativeInput;

typedef struct {
    EmberNativeInput state;
    double camera_until;
} EmberNativeInputState;

#define EMBER_CAMERA_PULSE_SECONDS 0.05

static inline uint64_t ember_native_action(const char *name) {
    if (!name) return 0;
    if (!strcmp(name,"A")) return DM_BTN_A;
    if (!strcmp(name,"B")) return DM_BTN_B;
    if (!strcmp(name,"X")) return DM_BTN_X;
    if (!strcmp(name,"Y")) return DM_BTN_Y;
    if (!strcmp(name,"L")) return DM_BTN_L;
    if (!strcmp(name,"R")) return DM_BTN_R;
    if (!strcmp(name,"ZL")) return DM_BTN_ZL;
    if (!strcmp(name,"ZR")) return DM_BTN_ZR;
    return 0;
}

static inline void ember_native_axes(double x, double y, int32_t *ox, int32_t *oy) {
    if (!isfinite(x) || !isfinite(y)) { *ox=0; *oy=0; return; }
    // First bound individual components so hypot cannot overflow on bad input.
    x=fmax(-1.0,fmin(1.0,x)); y=fmax(-1.0,fmin(1.0,y));
    double span=fmax(1.0,hypot(x,y));
    *ox=(int32_t)lrint(x/span*32767.0);
    *oy=(int32_t)lrint(y/span*32767.0);
}

static inline bool ember_native_expire_camera(EmberNativeInputState *s, double now) {
    if (s->camera_until==0 || (isfinite(now) && now<s->camera_until)) return false;
    s->camera_until=0; s->state.rx=0; s->state.ry=0;
    return true;
}

static inline void ember_native_update(EmberNativeInputState *s, uint64_t buttons,
    double move_x,double move_y,bool camera_active,double cam_x,double cam_y,double now) {
    s->state.buttons=buttons;
    // UIKit movement is down-positive, the host stick is up-positive.
    ember_native_axes(move_x,-move_y,&s->state.lx,&s->state.ly);
    ember_native_expire_camera(s,now);
    if (!camera_active || !isfinite(cam_x) || !isfinite(cam_y) || !isfinite(now)) {
        s->state.rx=0; s->state.ry=0; s->camera_until=0;
    } else if (cam_x!=0.0 || cam_y!=0.0) {
        // Camera deltas have already had the user's inversion applied. A
        // bounded momentary stick pulse avoids continuing to turn after a swipe.
        ember_native_axes(cam_x,cam_y,&s->state.rx,&s->state.ry);
        s->camera_until=(s->state.rx || s->state.ry) ? now+EMBER_CAMERA_PULSE_SECONDS:0;
    }
}

static inline void ember_native_reset(EmberNativeInputState *s) {
    *s=(EmberNativeInputState){0};
}
#endif
