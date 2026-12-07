// Compiled into the standalone shell. The editor and the input renderer share these frames.
#include <math.h>
#import "BombermanSkin.h"
#import "app_settings.h"
#define PORT_TITLE @"SUPER BOMBERMAN R 2"
#define PORT_OUTPUT_KEY @"BombermanOutputHeight"

static NSString *const bmSavedLayout = @"Bomberman.ReferenceLayout.v1";
static NSArray *bmControlIDs(void) {
    return @[@"MOVE", @"A", @"Y", @"X", @"PLUS", @"GEAR", @"B", @"L", @"R", @"ZL", @"ZR", @"LS", @"RS", @"MINUS"];
}
static NSString *bmName(NSString *k) {
    return (@{@"MOVE":@"แป้นเดิน", @"A":@"ระเบิด", @"PLUS":@"พักเกม", @"GEAR":@"ตั้งค่า"})[k] ?: k;
}
// Each entry is [center X, center Y, width as a fraction of the short edge, visible].
static NSDictionary *bmDefaults(void) {
    NSMutableDictionary *d = [@{@"MOVE":@[@.115,@.746,@.46,@YES], @"A":@[@.886,@.769,@.421,@YES],
        @"Y":@[@.834,@.489,@.176,@YES], @"X":@[@.941,@.489,@.176,@YES],
        @"PLUS":@[@.871,@.064,@.144,@YES], @"GEAR":@[@.942,@.064,@.144,@YES]} mutableCopy];
    int i=0;
    for (NSString *key in bmControlIDs()) if (!d[key]) {
        d[key]=@[@(.30 + .10*(i%5)), @(.25 + .2*(i/5)), @.12, @NO]; i++;
    }
    return d;
}

#import "PortThaiControls.h"
