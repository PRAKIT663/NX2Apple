#pragma once
#import <UIKit/UIKit.h>
#import <ImageIO/ImageIO.h>
#include <string.h>
#import "NXButtonGeometry.h"

#define NX_NAME(name, x, y, size) @#name,
static NSString *const NXNames[NXCount] = { NX_BUTTONS(NX_NAME) };
#undef NX_NAME

static inline NSDictionary *nxTemplate(void) {
#define NX_ROW(name, cx, cy, width) @#name: @{@"x": @(cx), @"y": @(cy), @"size": @(width), @"opacity": @0.85},
    return @{@"enabled": @YES, @"opacity": @1, @"buttons": @{ NX_BUTTONS(NX_ROW) }};
#undef NX_ROW
}

static inline NSURL *nxButtonDirectory(void) {
    NSFileManager *fm = NSFileManager.defaultManager;
    NSURL *docs = [fm URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask].firstObject;
    NSURL *dir = [docs URLByAppendingPathComponent:@"custom_buttons" isDirectory:YES];
    if (!dir || ![fm createDirectoryAtURL:dir withIntermediateDirectories:YES attributes:nil error:NULL]) return nil;
    NSURL *url = [dir URLByAppendingPathComponent:@"layout.json"];
    if (![fm fileExistsAtPath:url.path]) {
        NSData *data = [NSJSONSerialization dataWithJSONObject:nxTemplate()
            options:NSJSONWritingPrettyPrinted | NSJSONWritingSortedKeys error:NULL];
        [data writeToURL:url options:NSDataWritingWithoutOverwriting error:NULL];
    }
    return dir;
}

void nxPrepareButtonFiles(void);
void nxPrepareButtonFiles(void) { nxButtonDirectory(); }

static inline NSData *nxReadFile(NSURL *url, NSUInteger limit) {
    NSNumber *size = nil, *regular = nil;
    if (![url getResourceValue:&regular forKey:NSURLIsRegularFileKey error:NULL] || !regular.boolValue ||
        ![url getResourceValue:&size forKey:NSURLFileSizeKey error:NULL] || size.unsignedLongLongValue > limit) return nil;
    NSData *bytes = [NSData dataWithContentsOfURL:url options:0 error:NULL];
    return bytes.length && bytes.length <= limit ? bytes : nil;
}

static inline UIImage *nxButtonPNG(NSURL *url) {
    NSData *data = nxReadFile(url, 8 * 1024 * 1024);
    if (data.length < 24 || memcmp(data.bytes, "\x89PNG\r\n\x1a\n", 8)) return nil;
    CGImageSourceRef src = CGImageSourceCreateWithData((__bridge CFDataRef)data, NULL);
    if (!src) return nil;
    UIImage *image = nil;
    if (CGImageSourceGetCount(src) == 1 && CGImageSourceGetStatus(src) == kCGImageStatusComplete) {
        NSDictionary *meta = CFBridgingRelease(CGImageSourceCopyPropertiesAtIndex(src, 0, NULL));
        unsigned long long w = [meta[(__bridge NSString *)kCGImagePropertyPixelWidth] unsignedLongLongValue];
        unsigned long long h = [meta[(__bridge NSString *)kCGImagePropertyPixelHeight] unsignedLongLongValue];
        if (w && h && w <= 4096 && h <= 4096) {
            NSDictionary *opt = @{(__bridge NSString *)kCGImageSourceCreateThumbnailFromImageAlways: @YES,
                                  (__bridge NSString *)kCGImageSourceShouldCacheImmediately: @YES,
                                  (__bridge NSString *)kCGImageSourceThumbnailMaxPixelSize: @512};
            CGImageRef thumb = CGImageSourceCreateThumbnailAtIndex(src, 0, (__bridge CFDictionaryRef)opt);
            if (thumb) {
                if (CGImageSourceGetStatusAtIndex(src, 0) == kCGImageStatusComplete)
                    image = [UIImage imageWithCGImage:thumb];
                CGImageRelease(thumb);
            }
        }
    }
    CFRelease(src);
    return image;
}

static inline double nxValue(id value, double fallback, double lo, double hi) {
    if (![value isKindOfClass:NSNumber.class] || CFGetTypeID((__bridge CFTypeRef)value) == CFBooleanGetTypeID())
        return fallback;
    double v = [value doubleValue];
    return isfinite(v) && v >= lo && v <= hi ? v : fallback;
}

// A snapshot per pad. No filesystem access in the drawing or touch paths.
@interface NXButtonFiles : NSObject {
@public
    NXButtonSpec spec[NXCount];
    NXTarget target[NXCount];
    UIImage *image[NXCount];
}
- (void)fit:(CGRect)area;
@end

@implementation NXButtonFiles
- (instancetype)init {
    if (!(self = [super init])) return nil;
    NSURL *dir = nxButtonDirectory();
    NSData *data = nxReadFile([dir URLByAppendingPathComponent:@"layout.json"], 65536);
    NSDictionary *root = data ? [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL] : nil;
    if (![root isKindOfClass:NSDictionary.class] || [root[@"enabled"] isEqual:@NO]) return nil;
    NSDictionary *buttons = root[@"buttons"] ?: root;
    if (![buttons isKindOfClass:NSDictionary.class]) return nil;
    NSDictionary *defaults = nxTemplate()[@"buttons"];
    double master = nxValue(root[@"opacity"], 1, 0, 1);
    for (int i = 0; i < NXCount; ++i) {
        NSString *name = NXNames[i];
        NSDictionary *row = buttons[name], *base = defaults[name];
        if (![row isKindOfClass:NSDictionary.class]) row = nil;
        spec[i] = (NXButtonSpec){
            nxValue(row[@"x"], [base[@"x"] doubleValue], 0, 1),
            nxValue(row[@"y"], [base[@"y"] doubleValue], 0, 1),
            nxValue(row[@"size"], [base[@"size"] doubleValue], 16, 320),
            master * nxValue(row[@"opacity"], [base[@"opacity"] doubleValue], 0, 1)
        };
        image[i] = nxButtonPNG([dir URLByAppendingPathComponent:[name stringByAppendingString:@".png"]]);
    }
    return self;
}
- (void)fit:(CGRect)area {
    if (CGRectIsEmpty(area) || CGRectIsNull(area)) return;
    for (int i = 0; i < NXCount; ++i)
        target[i] = nxTarget(spec[i], area.origin.x, area.origin.y, area.size.width, area.size.height);
}
@end
