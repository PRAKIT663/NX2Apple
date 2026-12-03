#pragma once
#import <UIKit/UIKit.h>
#import "OriginalTouchSkin.h"

/* Only reads normalized, size-bounded PNGs created by the app's own importer.
 * Main-thread overlay code owns this cache; a missing image falls back. */
static NSMutableDictionary<NSString *, UIImage *> *dm_skin_cache(void) {
    static NSMutableDictionary *cache;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ cache=[NSMutableDictionary dictionary]; });
    return cache;
}
static void dm_invalidate_control_skin(void) {
    [dm_skin_cache() removeAllObjects];
}
static UIImage *dm_active_skin_image(NSString *slot) {
    static NSSet *slots; static dispatch_once_t once;
    dispatch_once(&once, ^{
        slots=[NSSet setWithArray:@[@"A",@"B",@"X",@"Y",@"L",@"R",@"ZL",@"ZR",@"LS",@"RS",
            @"DLEFT",@"DUP",@"DRIGHT",@"DDOWN",@"PAUSE",@"MINUS",@"PLUS",@"GEAR",@"STICK_RING",@"STICK_KNOB"]];
    });
    if (![slots containsObject:slot]) return nil;
    UIImage *image=dm_skin_cache()[slot]; if (image) return image;
    NSURL *support=[NSFileManager.defaultManager URLsForDirectory:NSApplicationSupportDirectory inDomains:NSUserDomainMask].firstObject;
    NSURL *folder=[support URLByAppendingPathComponent:@"RuntimeControlSkin" isDirectory:YES];
    NSURL *file=[folder URLByAppendingPathComponent:[slot stringByAppendingString:@".png"]];
    NSDictionary *values=[file resourceValuesForKeys:@[NSURLIsRegularFileKey,NSURLIsSymbolicLinkKey,NSURLFileSizeKey] error:NULL];
    if ([values[NSURLIsRegularFileKey] boolValue] && ![values[NSURLIsSymbolicLinkKey] boolValue] &&
        [values[NSURLFileSizeKey] unsignedLongLongValue] <= 1024*1024) {
        NSData *bytes=[NSData dataWithContentsOfURL:file options:0 error:NULL];
        if (bytes.length && bytes.length<=1024*1024) {
            UIImage *candidate=[UIImage imageWithData:bytes scale:3];
            if (candidate.CGImage && CGImageGetWidth(candidate.CGImage)==160 && CGImageGetHeight(candidate.CGImage)==160) image=candidate;
        }
    }
    image=image ?: dm_original_skin_image(slot);
    if (image) dm_skin_cache()[slot]=image;
    return image;
}
