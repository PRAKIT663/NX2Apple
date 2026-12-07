// Compiled into the standalone shell. The editor and the input renderer share these frames.
#include <math.h>
#import "NarutoSkin.h"
#import "app_settings.h"
#define PORT_TITLE @"Naruto Storm 4 · Road to Boruto"
#define PORT_OUTPUT_KEY @"NarutoOutputHeight"

static NSString *const bmSavedLayout = @"Naruto.ReferenceLayout.v1";
#import "vpad_mods.h"
#import <sys/utsname.h>
static NSInteger nrDefaultHeight(void) { struct utsname u; uname(&u); return !strcmp(u.machine,"iPhone14,4") || !strcmp(u.machine,"iPhone14,5") ? 480 : 540; }
static NSArray *bmControlIDs(void) { return @[@"MOVE", @"STICK", @"CAM", @"A", @"B", @"X", @"Y", @"L", @"ZL", @"R", @"ZR", @"PLUS", @"MINUS", @"GEAR", @"LS", @"RS"]; }
static NSString *bmName(NSString *k) { return (@{@"MOVE":@"เครื่องมือนินจา", @"STICK":@"เคลื่อนที่", @"CAM":@"ก้านขวา / สลับหัวหน้า", @"A":@"โจมตี", @"B":@"กระโดด", @"X":@"จักระ", @"Y":@"ชูริเคน", @"L":@"ตัวช่วยซ้าย", @"ZL":@"สลับร่าง", @"R":@"ตัวช่วยขวา", @"ZR":@"ป้องกัน", @"PLUS":@"พักเกม", @"MINUS":@"ลบ", @"GEAR":@"ตั้งค่า", @"LS":@"กดก้านซ้าย", @"RS":@"กดก้านขวา"})[k] ?: k; }
static NSDictionary *bmDefaults(void) { return @{
    @"MOVE": @[@0.24, @0.8, @0.19, @YES],
    @"STICK": @[@0.1, @0.74, @0.33, @YES],
    @"CAM": @[@0.79, @0.4, @0.15, @YES],
    @"A": @[@0.92, @0.69, @0.23, @YES],
    @"B": @[@0.84, @0.86, @0.19, @YES],
    @"X": @[@0.84, @0.52, @0.19, @YES],
    @"Y": @[@0.76, @0.69, @0.19, @YES],
    @"L": @[@0.082, @0.18, @0.21, @YES],
    @"ZL": @[@0.082, @0.33, @0.21, @YES],
    @"R": @[@0.918, @0.18, @0.21, @YES],
    @"ZR": @[@0.918, @0.33, @0.21, @YES],
    @"PLUS": @[@0.57, @0.08, @0.1, @YES],
    @"MINUS": @[@0.43, @0.08, @0.1, @YES],
    @"GEAR": @[@0.5, @0.08, @0.1, @YES],
    @"LS": @[@0.29, @0.35, @0.11, @NO],
    @"RS": @[@0.71, @0.35, @0.11, @NO]
}; }
#import "NarutoHome.h"
