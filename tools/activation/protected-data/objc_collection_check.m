// Contract for an authorized application's existing activation completion.
// No game-specific code or assets are used.
#import <Foundation/Foundation.h>
#import "ProtectedDataKit-Swift.h"
#include "protected_archive_io.h"

ProtectedArchiveCollection *open_protected_release(NSURL *manifest, NSURL *endpoint,
    NSString *appID, NSString *token, void (^ready)(NSString *), void (^lost)(void)) {
    NSError *error=nil;
    ProtectedArchiveCollection *collection=[[ProtectedArchiveCollection alloc]
        initWithManifestURL:manifest endpoint:endpoint appID:appID installationToken:token error:&error];
    if (!collection) { ready(nil); return nil; }
    [collection authorize:^(BOOL allowed) {
        if (!allowed) { ready(nil); return; }
        ready([collection logicalPathForOriginalName:@"archive.img"]);
    } onAccessLost:lost];
    return collection;
}
