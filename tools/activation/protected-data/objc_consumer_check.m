// Compile-only contract for native clients of ProtectedDataKit.
// No game data or application-specific launch path is referenced.
#import <Foundation/Foundation.h>
#import "ProtectedDataKit-Swift.h"
#include "protected_file_source.h"

ProtectedDataAccess *nxpd_create_access(NSURL *file, NSURL *endpoint,
                                      NSString *appID, NSString *token,
                                      void (^opened)(uint64_t),
                                      void (^lost)(void)) {
    ProtectedDataAccess *access = [[ProtectedDataAccess alloc]
        initWithFile:file endpoint:endpoint game:appID installationToken:token];
    [access authorize:^(uint64_t handle) {
        nxpd_file_source source;
        opened(nxpd_file_init(&source, handle) ? handle : 0);
    } onAccessLost:lost];
    return access;
}
