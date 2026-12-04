#pragma once
#import <UIKit/UIKit.h>
#include <math.h>
#include <stdlib.h>
#import "runtime_kit_defaults.h"
#import "EmberTouchSkinAssets.h"

/* Visual-only artwork. The native pad still owns geometry, touch routing,
 * input publication, controller visibility and lifecycle. */
static NSString *dm_skin_theme(void) {
    const char *value = getenv("DM_TOUCH_THEME");
    return value && *value ? ([NSString stringWithUTF8String:value] ?: DM_RUNTIME_DEFAULT_THEME_NS) : DM_RUNTIME_DEFAULT_THEME_NS;
}
static CGFloat dm_skin_opacity(void) {
    const char *value = getenv("DM_TOUCH_OPACITY");
    if (!value || !*value) return 1;
    char *end = NULL; double opacity = strtod(value, &end);
    return end && !*end && isfinite(opacity) ? fmax(0.25, fmin(1., opacity)) : 1;
}
static NSMutableDictionary<NSString *, UIImage *> *dm_skin_cache(void) {
    static NSMutableDictionary *cache;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ cache = [NSMutableDictionary dictionary]; });
    return cache;
}
static void dm_invalidate_control_skin(void) {
    [dm_skin_cache() removeAllObjects];
}
static UIImage *dm_active_skin_image(NSString *slot) {
    static NSSet<NSString *> *slots;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        slots = [NSSet setWithArray:@[@"A",@"B",@"X",@"Y",@"L",@"R",@"ZL",@"ZR",@"LS",@"RS",
            @"DLEFT",@"DUP",@"DRIGHT",@"DDOWN",@"PAUSE",@"MINUS",@"PLUS",@"GEAR",@"STICK_RING",@"STICK_KNOB"]];
    });
    if (![slots containsObject:slot]) return nil;
    NSString *theme = dm_skin_theme();
    NSString *key = [NSString stringWithFormat:@"%@/%@", theme, slot];
    UIImage *image = dm_skin_cache()[key];
    if (image) return image;
    // Same normalized, bounded app-owned PNG import location as the old kit.
    NSURL *support = [NSFileManager.defaultManager URLsForDirectory:NSApplicationSupportDirectory inDomains:NSUserDomainMask].firstObject;
    NSURL *folder = [support URLByAppendingPathComponent:@"RuntimeControlSkin" isDirectory:YES];
    NSURL *file = [folder URLByAppendingPathComponent:[slot stringByAppendingString:@".png"]];
    NSDictionary *values = [file resourceValuesForKeys:@[NSURLIsRegularFileKey,NSURLIsSymbolicLinkKey,NSURLFileSizeKey] error:NULL];
    if ([values[NSURLIsRegularFileKey] boolValue] && ![values[NSURLIsSymbolicLinkKey] boolValue] &&
        [values[NSURLFileSizeKey] unsignedLongLongValue] <= 1024*1024) {
        NSData *bytes = [NSData dataWithContentsOfURL:file options:0 error:NULL];
        if (bytes.length && bytes.length <= 1024*1024) {
            UIImage *candidate = [UIImage imageWithData:bytes scale:3];
            if (candidate.CGImage && CGImageGetWidth(candidate.CGImage)==160 && CGImageGetHeight(candidate.CGImage)==160)
                image = candidate;
        }
    }
    image = image ?: dm_builtin_skin_image(theme, slot);
    if (image) dm_skin_cache()[key] = image;
    return image;
}
