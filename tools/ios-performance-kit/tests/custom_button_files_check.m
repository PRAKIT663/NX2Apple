#import <Foundation/Foundation.h>
#import "CustomButtonFiles.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    @autoreleasepool {
        NSFileManager *fm=NSFileManager.defaultManager;
        NSURL *root=[fm.temporaryDirectory URLByAppendingPathComponent:NSUUID.UUID.UUIDString isDirectory:YES];
        assert([fm createDirectoryAtURL:root withIntermediateDirectories:YES attributes:nil error:NULL]);
        NSURL *folder=dm_custom_button_seed_at(root);
        assert(folder && [folder.lastPathComponent isEqualToString:@"custom_buttons"]);
        NSURL *layout=[folder URLByAppendingPathComponent:@"layout.json"];
        NSData *raw=[NSData dataWithContentsOfURL:layout];
        NSDictionary *json=[NSJSONSerialization JSONObjectWithData:raw options:0 error:NULL];
        assert([json[@"buttons"] count]==18);
        assert([json[@"enabled"] boolValue] && [json[@"opacity"] doubleValue]==1);
        for (NSDictionary *b in [json[@"buttons"] allValues]) {
            assert([b[@"x"] doubleValue]>=0 && [b[@"x"] doubleValue]<=1);
            assert([b[@"y"] doubleValue]>=0 && [b[@"y"] doubleValue]<=1);
            assert([b[@"size"] doubleValue]>=0.04 && [b[@"size"] doubleValue]<=0.45);
        }
        NSData *edited=[@"user file" dataUsingEncoding:NSUTF8StringEncoding];
        assert([edited writeToURL:layout atomically:YES]);
        assert(dm_custom_button_seed_at(root));
        assert([[NSData dataWithContentsOfURL:layout] isEqualToData:edited]);
        assert([fm removeItemAtURL:layout error:NULL]);
        assert(dm_custom_button_seed_at(root));
        assert([[NSData dataWithContentsOfURL:layout] isEqualToData:raw]);
        assert([fm removeItemAtURL:folder error:NULL]);
        assert([fm createSymbolicLinkAtURL:folder withDestinationURL:root error:NULL]);
        assert(dm_custom_button_seed_at(root)==nil);
        assert([fm removeItemAtURL:root error:NULL]);
        puts("custom button folder and template tests passed");
    }
    return 0;
}
