#pragma once
#include <stdbool.h>

typedef enum { StrayAccessRetry, StrayAccessGranted, StrayAccessDenied, StrayAccessCheckLocal } StrayAccess;

// allowed is 1 or 0 for a JSON boolean, and -1 for an absent or malformed reply.
static inline StrayAccess stray_access_result(bool redeeming, long status, bool failed, bool offline, int allowed) {
    if (failed) return !redeeming && offline && status == 0 ? StrayAccessCheckLocal : StrayAccessRetry;
    if (status == 200 && allowed == 1) return StrayAccessGranted;
    if (status == (redeeming ? 403 : 200) && allowed == 0) return StrayAccessDenied;
    return StrayAccessRetry;
}
