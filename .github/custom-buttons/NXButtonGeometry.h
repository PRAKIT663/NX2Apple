#pragma once
#include <math.h>
#include <stdint.h>

// Order matches dm_input.h. Keep the two analog controls after the 16 bits.
// Name, normalized center, diameter in points on a 760 x 360 control area.
#define NX_BUTTONS(APPLY) \
    APPLY(A,          .930, .615, 62) \
    APPLY(B,          .850, .795, 58) \
    APPLY(X,          .850, .435, 58) \
    APPLY(Y,          .770, .615, 58) \
    APPLY(L3,         .073, .870, 38) \
    APPLY(R3,         .945, .870, 38) \
    APPLY(L,          .182, .110, 50) \
    APPLY(R,          .818, .110, 50) \
    APPLY(ZL,         .060, .210, 56) \
    APPLY(ZR,         .940, .210, 56) \
    APPLY(Plus,       .615, .090, 54) \
    APPLY(Minus,      .385, .090, 54) \
    APPLY(Dpad_Left,  .235, .740, 40) \
    APPLY(Dpad_Up,    .292, .620, 40) \
    APPLY(Dpad_Right, .349, .740, 40) \
    APPLY(Dpad_Down,  .292, .860, 40) \
    APPLY(L_Stick,    .122, .562, 130) \
    APPLY(R_Stick,    .638, .770, 104)

#define NX_ENUM(name, x, y, size) NX_##name,
enum { NX_BUTTONS(NX_ENUM) NXCount };
#undef NX_ENUM

typedef struct { double x, y, size, opacity; } NXButtonSpec;
typedef struct { double x, y, r; } NXTarget;

static inline NXTarget nxTarget(NXButtonSpec b, double x, double y, double w, double h) {
    double scale = fmin(1.35, fmin(w / 760., h / 360.));
    double r = b.size * scale / 2;
    return (NXTarget){ x + fmax(r, fmin(w-r, w*b.x)), y + fmax(r, fmin(h-r, h*b.y)), r };
}

static inline double nxDistance(NXTarget t, double x, double y) {
    return t.r > 0 ? hypot(x-t.x, y-t.y) / t.r : INFINITY;
}

// Thumbs may roll between adjacent directions or face buttons. Never pair
// opposite D-pad arms, even when the user places them on top of each other.
static inline uint64_t nxCluster(const NXTarget *t, double x, double y, int first) {
    uint64_t bits = 0;
    double nearest = INFINITY;
    int best = -1;
    for (int i = first; i < first+4; ++i) {
        double d = nxDistance(t[i], x, y);
        if (d <= (first == NX_A ? 1.23 : 1.56)) {
            bits |= UINT64_C(1) << i;
            if (d < nearest) { best = i; nearest = d; }
        }
    }
    if (first == NX_Dpad_Left && best >= 0) {
        bits &= ~(UINT64_C(1) << (best ^ 2));
        int a = best ^ 1, b = best ^ 3;
        if (nxDistance(t[a], x, y) <= nxDistance(t[b], x, y))
            bits &= ~(UINT64_C(1) << b);
        else
            bits &= ~(UINT64_C(1) << a);
        if (nearest < .70) bits = UINT64_C(1) << best;
    }
    return bits;
}
