#import <UIKit/UIKit.h>
#import "RuntimeNativeInputRouter.h"

// Compile/link check only. The host owns its virtual-touch state and session
// entitlement. This synthetic endpoint contains no renderer or game code.
void dm_input_set(uint64_t buttons,int32_t lx,int32_t ly,int32_t rx,int32_t ry) {
    (void)buttons; (void)lx; (void)ly; (void)rx; (void)ry;
}
@interface NativeInputConsumer : UIViewController
@property(nonatomic,strong) EmberNativeInputRouter *router;
@property(nonatomic,strong) EmberRuntimeControlBridge *controls;
@end
@implementation NativeInputConsumer
- (void)prepare {
    self.router=[[EmberNativeInputRouter alloc] initWithSink:^(EmberNativeInput s) {
        dm_input_set(s.buttons,s.lx,s.ly,s.rx,s.ry);
    }];
    __weak EmberNativeInputRouter *weakRouter=self.router;
    self.controls=[[EmberRuntimeControlBridge alloc] initWithInputHandler:^(EmberRuntimeInputFrame *frame) {
        [weakRouter acceptFrame:frame];
    }];
    [self.controls mountInViewController:self container:self.view];
}
- (void)hostVerified:(BOOL)authorized foreground:(BOOL)foreground {
    [self.controls setAuthorized:authorized]; [self.controls setSuspended:!foreground];
    if (!authorized || !foreground) [self.router neutralize];
}
- (void)stop {
    [self.controls unmount]; [self.router neutralize]; self.controls=nil; self.router=nil;
}
@end
int main(void) { return 0; }
