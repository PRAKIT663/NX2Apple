#include "../../frontend-ios/Shell/App/StrayAccessPolicy.h"
#include <assert.h>

int main(void) {
    assert(stray_access_result(true, 200, false, false, 1) == StrayAccessGranted);
    assert(stray_access_result(false, 200, false, false, 1) == StrayAccessGranted);
    assert(stray_access_result(false, 200, false, false, 0) == StrayAccessDenied);
    assert(stray_access_result(true, 403, false, false, 0) == StrayAccessDenied);
    assert(stray_access_result(false, 0, true, true, -1) == StrayAccessCheckLocal);
    assert(stray_access_result(true, 0, true, true, -1) == StrayAccessRetry);
    assert(stray_access_result(false, 0, true, false, -1) == StrayAccessRetry);
    assert(stray_access_result(false, 200, false, false, -1) == StrayAccessRetry);
    assert(stray_access_result(false, 500, false, false, 1) == StrayAccessRetry);
    return 0;
}
