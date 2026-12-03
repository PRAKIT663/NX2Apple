#ifndef EMBER_RUNTIME_NATIVE_INPUT_PORT_H
#define EMBER_RUNTIME_NATIVE_INPUT_PORT_H
#include "RuntimeNativeInput.h"

// Optional virtual-touch source. The existing native owner keeps the lock,
// physical controllers, motion and the sole publish path. A generation is
// input-lifecycle state only, not an app access credential.
typedef struct {
    uint64_t generation;
    bool active;
    EmberNativeInput input;
} EmberNativeInputPort;

static inline void ember_port_reset(EmberNativeInputPort *p) {
    p->active=false; p->input=(EmberNativeInput){0};
}
static inline uint64_t ember_port_begin(EmberNativeInputPort *p) {
    ember_port_reset(p);
    if (++p->generation==0) ++p->generation;
    p->active=true;
    return p->generation;
}
static inline int32_t ember_port_axis(int32_t a) {
    return a>32767 ? 32767 : a< -32767 ? -32767 : a;
}
static inline bool ember_port_accept(EmberNativeInputPort *p,uint64_t generation,EmberNativeInput s) {
    if (!p->active || generation==0 || p->generation!=generation) return false;
    p->input=(EmberNativeInput){s.buttons & (DM_BTN_A|DM_BTN_B|DM_BTN_X|DM_BTN_Y|DM_BTN_L|DM_BTN_R|DM_BTN_ZL|DM_BTN_ZR),
        ember_port_axis(s.lx),ember_port_axis(s.ly),ember_port_axis(s.rx),ember_port_axis(s.ry)};
    return true;
}
static inline bool ember_port_end(EmberNativeInputPort *p,uint64_t generation) {
    if (!p->active || p->generation!=generation || !generation) return false;
    ember_port_reset(p); return true;
}
static inline int64_t ember_port_norm(int32_t x,int32_t y) {
    x=ember_port_axis(x); y=ember_port_axis(y);
    return (int64_t)x*x+(int64_t)y*y;
}
static inline EmberNativeInput ember_port_merge(const EmberNativeInputPort *p,EmberNativeInput existing) {
    if (!p->active) return existing; // exact legacy result with the feature off
    EmberNativeInput incoming=p->input;
    existing.buttons|=incoming.buttons;
    // Keep an entire stick together; do not manufacture diagonals from two sources.
    if (ember_port_norm(incoming.lx,incoming.ly)>ember_port_norm(existing.lx,existing.ly)) {
        existing.lx=incoming.lx; existing.ly=incoming.ly;
    }
    if (ember_port_norm(incoming.rx,incoming.ry)>ember_port_norm(existing.rx,existing.ry)) {
        existing.rx=incoming.rx; existing.ry=incoming.ry;
    }
    return existing;
}

// Optional entry points installed in the generic native owner. Thread safe.
// The host calls begin only after it has checked its own current session.
// A native reset makes all old generations stale (including delayed camera timers).
uint64_t dm_ember_input_begin(void);
bool dm_ember_input_current(uint64_t generation);
bool dm_ember_input_submit(uint64_t generation,EmberNativeInput s);
void dm_ember_input_end(uint64_t generation);
#endif
