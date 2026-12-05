#pragma once
#include <math.h>
#include <stdint.h>

// Convert finger velocity (points/second) to a right-stick command.
// Sampling the same swipe at 60 or 120 Hz gives the same turn rate.
typedef struct {
    int32_t x, y;
    double expiry;
} dm_relative_sample;

static inline dm_relative_sample dm_relative_motion(double dx, double dy, double dt) {
    dm_relative_sample sample = {0};
    if (!isfinite(dx) || !isfinite(dy) || !isfinite(dt) || dt <= 0) return sample;
    // A new movement after a long stationary hold starts responding immediately.
    double interval = fmin(1.0 / 30, fmax(dt, 1.0 / 240));
    double scale = 32767.0 / fmax(600.0 * interval, hypot(dx, dy));
    sample.x = (int32_t)lround(dx * scale);
    sample.y = (int32_t)lround(-dy * scale);
    sample.expiry = fmax(1.0 / 60, interval);
    return sample;
}
