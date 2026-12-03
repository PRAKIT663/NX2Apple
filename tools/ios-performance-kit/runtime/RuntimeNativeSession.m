#import "RuntimeNativeSession.h"
#import "RuntimeNativeInputPort.h"

@interface EmberNativeControlsSession ()
- (void)publishInput:(EmberNativeInput)input;
@end

@implementation EmberNativeControlsSession {
    EmberRuntimeControlBridge *_controls;
    EmberNativeInputRouter *_router;
    uint64_t _generation;
    BOOL _mounted;
}
- (instancetype)init {
    if ((self=[super init])) {
        __weak EmberNativeControlsSession *weakSelf=self;
        _router=[[EmberNativeInputRouter alloc] initWithSink:^(EmberNativeInput input) {
            [weakSelf publishInput:input];
        }];
        _controls=[[EmberRuntimeControlBridge alloc] initWithInputHandler:^(EmberRuntimeInputFrame *frame) {
            EmberNativeControlsSession *owner=weakSelf;
            if (owner && owner->_generation) [owner->_router acceptFrame:frame];
        }];
    }
    return self;
}
- (void)publishInput:(EmberNativeInput)input {
    if (!_generation) return;
    if (!dm_ember_input_submit(_generation,input)) {
        // The existing native owner invalidated this generation. Stop old
        // callbacks and require a fresh host lifecycle check before resuming.
        _generation=0;
        [_controls setSuspended:YES];
        [_router neutralize];
    }
}
- (void)pause {
    NSParameterAssert(NSThread.isMainThread);
    uint64_t previous=_generation;
    _generation=0;
    if (previous) dm_ember_input_end(previous);
    [_controls setSuspended:YES];
    [_router neutralize];
}
- (void)mountInViewController:(UIViewController *)parent container:(UIView *)container {
    NSParameterAssert(NSThread.isMainThread);
    [self unmount];
    [_controls mountInViewController:parent container:container];
    _mounted=YES;
}
- (void)applyVerifiedAuthorization:(BOOL)authorized foreground:(BOOL)foreground {
    NSParameterAssert(NSThread.isMainThread);
    if (!_mounted || !authorized || !foreground) {
        [self pause]; [_controls setAuthorized:authorized && _mounted]; return;
    }
    // A repeated positive check must not release held controls.
    if (_generation && dm_ember_input_current(_generation)) return;
    [self pause];
    [_controls setSuspended:YES];
    [_controls setAuthorized:YES];
    [_router neutralize];
    _generation=dm_ember_input_begin();
    [_controls setSuspended:NO];
}
- (void)openSettings {
    NSParameterAssert(NSThread.isMainThread);
    if (_mounted) [_controls openSettings];
}
- (void)unmount {
    NSParameterAssert(NSThread.isMainThread);
    [self pause];
    [_controls unmount]; _mounted=NO;
}
- (void)dealloc {
    // Only the native publisher is accessed here; UIKit teardown is the
    // host's explicit unmount responsibility on the main thread.
    if (_generation) dm_ember_input_end(_generation);
}
@end
