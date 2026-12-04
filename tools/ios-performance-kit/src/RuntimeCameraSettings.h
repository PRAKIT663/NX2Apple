#pragma once
#import <UIKit/UIKit.h>
#include <stdlib.h>
#include <string.h>
#include "camera_policy.h"

/* Use the old generic camera policy only on the native virtual right stick.
 * Physical controllers, the left stick, shake, touch screen and mouse are unchanged. */
static int dm_runtime_camera_area(void) {
    const char *v = getenv("DM_CAMERA_AREA");
    if (!v) return DM_CAMERA_RIGHT;
    if (!strcmp(v, "0")) return DM_CAMERA_OFF;
    if (!strcmp(v, "2")) return DM_CAMERA_HALF;
    if (!strcmp(v, "3")) return DM_CAMERA_FREE;
    return DM_CAMERA_RIGHT;
}
static BOOL dm_runtime_camera_hit(CGRect rect, CGPoint p) {
    if (CGRectIsEmpty(rect)) return NO;
    return dm_camera_accept(dm_runtime_camera_area(),
        (p.x-CGRectGetMinX(rect))/CGRectGetWidth(rect),
        (p.y-CGRectGetMinY(rect))/CGRectGetHeight(rect));
}
static void dm_runtime_camera_apply(int32_t *x, int32_t *y) {
    const char *v = getenv("DM_CAMERA_GAIN"); char *end = NULL;
    double gain = v ? strtod(v, &end) : 1.;
    if (!v || v == end || *end) gain = 1.;
    const char *flipX = getenv("DM_CAMERA_INVERT_X"), *flipY = getenv("DM_CAMERA_INVERT_Y");
    dm_camera_axes(x, y, gain, flipX && !strcmp(flipX,"1"), flipY && !strcmp(flipY,"1"),
                   dm_runtime_camera_area() != DM_CAMERA_OFF);
}
