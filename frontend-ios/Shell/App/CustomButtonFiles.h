// Shared by the library shell and the runtime gamepad. No engine dependency.
#pragma once
#import <Foundation/Foundation.h>

static inline NSDictionary *dm_custom_button_defaults(void) {
    // Coordinates are fractions of the safe rectangle, sizes fractions of its shorter side.
    // A 780 x 370 reference landscape puts the controls clear of the centre and gear.
    const struct { const char *name; double x, y, size; } values[] = {
        {"A",732,233,54}, {"B",676,289,54}, {"X",676,177,54}, {"Y",620,233,54},
        {"L3",120,48,48}, {"R3",660,48,48}, {"L",48,119,58}, {"R",732,119,58},
        {"ZL",48,48,60}, {"ZR",732,48,60}, {"Plus",460,40,66}, {"Minus",320,40,66},
        {"Dpad_Left",182,257,42}, {"Dpad_Up",226,213,42}, {"Dpad_Right",270,257,42}, {"Dpad_Down",226,301,42},
        {"L_Stick",92,245,138}, {"R_Stick",518,277,112}
    };
    NSMutableDictionary *buttons=[NSMutableDictionary dictionary];
    for (NSUInteger i=0;i<sizeof(values)/sizeof(values[0]);i++)
        buttons[@(values[i].name)]=@{@"x":@(values[i].x/780), @"y":@(values[i].y/370), @"size":@(values[i].size/370)};
    return @{@"version":@1, @"enabled":@YES, @"opacity":@1.0, @"buttons":buttons};
}

// Refuse non-directories and symlinks. Never replace an existing user file.
static inline NSURL *dm_custom_button_folder_at(NSURL *docs) {
    NSFileManager *fm=NSFileManager.defaultManager;
    if (!docs) return nil;
    NSURL *folder=[docs URLByAppendingPathComponent:@"custom_buttons" isDirectory:YES];
    NSDictionary *v=[folder resourceValuesForKeys:@[NSURLIsDirectoryKey,NSURLIsSymbolicLinkKey] error:NULL];
    if ([v[NSURLIsSymbolicLinkKey] boolValue]) return nil;
    if (![v[NSURLIsDirectoryKey] boolValue] &&
        ![fm createDirectoryAtURL:folder withIntermediateDirectories:YES attributes:nil error:NULL]) return nil;
    [folder removeAllCachedResourceValues];
    v=[folder resourceValuesForKeys:@[NSURLIsDirectoryKey,NSURLIsSymbolicLinkKey] error:NULL];
    if (![v[NSURLIsDirectoryKey] boolValue] || [v[NSURLIsSymbolicLinkKey] boolValue]) return nil;
    return folder;
}
static inline NSURL *dm_custom_button_seed_at(NSURL *docs) {
    NSURL *folder=dm_custom_button_folder_at(docs);
    if (!folder) return nil;
    NSURL *file=[folder URLByAppendingPathComponent:@"layout.json" isDirectory:NO];
    if (![NSFileManager.defaultManager fileExistsAtPath:file.path]) {
        NSData *json=[NSJSONSerialization dataWithJSONObject:dm_custom_button_defaults()
            options:NSJSONWritingPrettyPrinted|NSJSONWritingSortedKeys error:NULL];
        if (json) [json writeToURL:file options:NSDataWritingWithoutOverwriting error:NULL];
    }
    return folder;
}

static inline NSURL *dm_custom_button_seed(void) {
    NSURL *docs=[NSFileManager.defaultManager URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask].firstObject;
    return dm_custom_button_seed_at(docs);
}
