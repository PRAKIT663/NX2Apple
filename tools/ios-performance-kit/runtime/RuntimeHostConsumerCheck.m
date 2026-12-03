@import UIKit;
#import <EmberRuntimeControls/EmberRuntimeControls-Swift.h>

// Separate Objective-C compile/link consumer. No fixture keys, game content,
// rendering implementation, or simulated entitlement are included.
@interface ConsumerCheckController : UIViewController
@property(nonatomic, strong) EmberRuntimeControlBridge *controls;
@property(nonatomic, copy) NSArray<NSString *> *actions;
@property(nonatomic) double moveX, moveY, cameraX, cameraY;
@property(nonatomic) BOOL cameraActive;
@end

@implementation ConsumerCheckController
- (void)prepareOverlay {
    __weak ConsumerCheckController *weakSelf = self;
    self.controls = [[EmberRuntimeControlBridge alloc] initWithInputHandler:^(EmberRuntimeInputFrame *frame) {
        ConsumerCheckController *owner = weakSelf;
        owner.actions = frame.pressedActions;
        owner.moveX = frame.movementX;
        owner.moveY = frame.movementY;
        owner.cameraX = frame.cameraDX;
        owner.cameraY = frame.cameraDY;
        owner.cameraActive = frame.cameraActive;
    }];
    [self.controls mountInViewController:self container:self.view];
}
- (void)hostVerifiedAuthorization:(BOOL)authorized foreground:(BOOL)foreground {
    [self.controls setAuthorized:authorized];
    [self.controls setSuspended:!foreground];
}
- (void)editControls { [self.controls openSettings]; }
- (void)stop { [self.controls unmount]; self.controls = nil; }
@end

// A link check only, never launched or distributed as an app.
int main(void) { return 0; }
