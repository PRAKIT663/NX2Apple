#include <assert.h>
#include "relative_camera.h"
int main(void) {
    dm_relative_sample a = dm_relative_motion(5, -2, 1.0/60);
    dm_relative_sample b = dm_relative_motion(2.5, -1, 1.0/120);
    assert(a.x == b.x && a.y == b.y && a.x > 0 && a.y > 0);
    assert(dm_relative_motion(-5, 2, 1.0/60).x == -a.x);
    assert(dm_relative_motion(0, 0, 1.0/60).x == 0);
    assert(dm_relative_motion(2, 1, 0).expiry == 0);
    assert(dm_relative_motion(12, 0, 1.0).expiry <= 1.0/30);
    assert(dm_relative_motion(1, 0, 1.0/120).expiry >= 1.0/60);
    assert(dm_relative_motion(500, 0, 1.0/60).x == 32767);
    dm_relative_sample diagonal = dm_relative_motion(500, 500, 1.0/60);
    assert(hypot(diagonal.x, diagonal.y) <= 32768);
}
